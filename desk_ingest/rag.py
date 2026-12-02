import json
import os
import time
import uuid
from pathlib import Path

import click
import tiktoken
from openai import OpenAI
from qdrant_client import QdrantClient, models

from google import genai
from google.genai import errors as genai_errors
from google.genai import types


CHUNK_TOKENS = 500
CHUNK_OVERLAP = 50
EMBED_BATCH_SIZE = 64
DEFAULT_COLLECTION = "meridian_policies"

# Same general-purpose tokenizer used in desk_chat.py. Token counts are an
# approximation for the embedding model, which is fine for chunk sizing.
encoding = tiktoken.get_encoding("cl100k_base")


# --------------------------------------------------
# 1. Chunking (fixed size, with overlap)
# --------------------------------------------------

def chunk_text(text, size=CHUNK_TOKENS, overlap=CHUNK_OVERLAP):
    """Split text into windows of `size` tokens that overlap by `overlap`."""

    tokens = encoding.encode(text)

    if not tokens:
        return []

    step = size - overlap
    chunks = []

    for start in range(0, len(tokens), step):
        window = tokens[start:start + size]
        chunk = encoding.decode(window).strip()

        if chunk:
            chunks.append(chunk)

        # The last window reached the end of the document.
        if start + size >= len(tokens):
            break

    return chunks


# --------------------------------------------------
# 2. Embeddings
#    embed_texts() returns (vectors, tokens_used)
# --------------------------------------------------

_local_model = None

GEMINI_BATCH_SIZE = 32


def _embed_gemini(texts):
    """
    Google AI Studio embeddings (gemini-embedding-2) with GEMINI_API_KEY.

    Important: for gemini-embedding-2, a plain list of strings is combined
    into ONE embedding. Wrapping each text in its own Content object is what
    returns one embedding per text.
    """
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise click.ClickException("GEMINI_API_KEY is missing.")

    model = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2")
    dimensions = int(os.getenv("GEMINI_EMBEDDING_DIMENSIONS", "768"))

    client = genai.Client(api_key=api_key)
    config = types.EmbedContentConfig(output_dimensionality=dimensions)

    vectors = []

    for start in range(0, len(texts), GEMINI_BATCH_SIZE):
        batch = texts[start:start + GEMINI_BATCH_SIZE]

        contents = [
            types.Content(parts=[types.Part.from_text(text=text)])
            for text in batch
        ]

        max_attempts = 4

        for attempt in range(1, max_attempts + 1):
            try:
                result = client.models.embed_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
                break

            except genai_errors.APIError as error:
                retryable = error.code in (429, 500, 503)

                if retryable and attempt < max_attempts:
                    wait_time = 2 ** attempt
                    click.echo(
                        f"Gemini returned {error.code}. "
                        f"Retrying in {wait_time} seconds...",
                        err=True,
                    )
                    time.sleep(wait_time)
                else:
                    raise click.ClickException(
                        f"Gemini embedding error: {error}"
                    )

        if len(result.embeddings) != len(batch):
            raise click.ClickException(
                f"Gemini returned {len(result.embeddings)} embeddings for "
                f"{len(batch)} texts."
            )

        vectors.extend(embedding.values for embedding in result.embeddings)

    # Approximate size report (the response does not include token usage).
    tokens = sum(len(encoding.encode(text)) for text in texts)

    return vectors, tokens


def get_embedding_provider():
    return os.getenv("EMBEDDING_PROVIDER", "gemini").lower()


def embed_texts(texts):
    """Embed a list of texts with the provider chosen in .env (raw, as-is)."""

    provider = get_embedding_provider()

    if provider == "gemini":
        return _embed_gemini(texts)

    raise click.ClickException(
        f"Unknown EMBEDDING_PROVIDER '{provider}'. "
        f"Use 'gemini', 'local', 'azure' or 'bedrock'."
    )


# gemini-embedding-2 has no task_type setting. Instead, documents and
# questions are wrapped in the text formats Google recommends for retrieval.
# Documents and questions MUST be embedded with matching formats.

def prepare_document(text, title=None):
    return f"title: {title or 'none'} | text: {text}"


def prepare_query(question):
    return f"task: question answering | query: {question}"


def embed_documents(chunks):
    """Embed document chunks for storage. Returns (vectors, tokens)."""

    if get_embedding_provider() == "gemini":
        chunks = [prepare_document(chunk) for chunk in chunks]

    return embed_texts(chunks)


def embed_query(question):
    """Embed one user question for search. Returns (vector, tokens)."""

    if get_embedding_provider() == "gemini":
        question = prepare_query(question)

    vectors, tokens = embed_texts([question])

    return vectors[0], tokens


# --------------------------------------------------
# 3. Qdrant helpers
# --------------------------------------------------

def get_qdrant_client():
    url = os.getenv("QDRANT_URL")
    api_key = os.getenv("QDRANT_API_KEY")

    if not url or not api_key:
        raise click.ClickException(
            "QDRANT_URL or QDRANT_API_KEY is missing."
        )

    return QdrantClient(url=url, api_key=api_key, timeout=60)


def get_collection_name(override=None):
    return override or os.getenv("QDRANT_COLLECTION", DEFAULT_COLLECTION)


def ensure_collection(client, name, dimension):
    """Create the collection if needed, and check the vector size matches."""

    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(
                size=dimension,
                distance=models.Distance.COSINE,
            ),
        )

        # Index used to find and replace all chunks of one document.
        client.create_payload_index(
            collection_name=name,
            field_name="source",
            field_schema=models.PayloadSchemaType.KEYWORD,
        )
        return

    existing = client.get_collection(name).config.params.vectors
    existing_size = getattr(existing, "size", None)

    if existing_size and existing_size != dimension:
        raise click.ClickException(
            f"Collection '{name}' stores {existing_size}-dimension vectors "
            f"but the embedding model returns {dimension}. "
            f"Run again with --reset to rebuild the collection."
        )


def make_point_id(source, chunk_number):
    """
    Stable ID for a chunk. The same document and chunk number always give
    the same ID, so re-running ingest overwrites instead of duplicating.
    """

    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source}#{chunk_number}"))


def delete_document_chunks(client, name, source):
    """Remove every stored chunk of one document (covers shrunk documents)."""

    client.delete(
        collection_name=name,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="source",
                        match=models.MatchValue(value=source),
                    )
                ]
            )
        ),
        wait=True,
    )


# --------------------------------------------------
# 4. desk ingest
# --------------------------------------------------

@click.command(name="ingest")
@click.option(
    "--dir",
    "-d",
    "directory",
    type=click.Path(exists=True, file_okay=False),
    default="policies",
    show_default=True,
    help="Folder containing the policy markdown files.",
)
@click.option(
    "--collection",
    default=None,
    help="Qdrant collection name (default: QDRANT_COLLECTION or "
         f"{DEFAULT_COLLECTION}).",
)
@click.option(
    "--reset",
    is_flag=True,
    help="Delete the collection first and rebuild it from scratch.",
)
def ingest(directory, collection, reset):
    """Chunk, embed and store the policy documents in Qdrant.

    Safe to run repeatedly: existing chunks are replaced, never duplicated.
    """

    root = Path(directory)
    files = sorted(root.rglob("*.md"))

    if not files:
        raise click.ClickException(f"No .md files found in {root}.")

    # ---- 1. Read and chunk everything before touching the database.
    documents = []

    for file in files:
        text = file.read_text(encoding="utf-8", errors="replace")
        chunks = chunk_text(text)
        source = file.relative_to(root).as_posix()

        if not chunks:
            click.echo(f"Skipping {source}: empty file.", err=True)
            continue

        documents.append((source, chunks))

    total_chunks = sum(len(chunks) for _, chunks in documents)

    click.echo(
        f"Found {len(documents)} document(s), {total_chunks} chunk(s) "
        f"({CHUNK_TOKENS} tokens, {CHUNK_OVERLAP} overlap).\n"
    )

    # ---- 2. Connect to Qdrant.
    client = get_qdrant_client()
    name = get_collection_name(collection)

    if reset and client.collection_exists(name):
        client.delete_collection(name)
        click.echo(f"Collection '{name}' deleted (--reset).\n")

    # ---- 3. Embed and store, one document at a time.
    collection_ready = False
    embedding_tokens = 0

    for source, chunks in documents:

        # Embed first. If this fails, the old chunks stay untouched.
        vectors, tokens = embed_documents(chunks)
        embedding_tokens += tokens

        if not collection_ready:
            ensure_collection(client, name, len(vectors[0]))
            collection_ready = True

        delete_document_chunks(client, name, source)

        points = [
            models.PointStruct(
                id=make_point_id(source, number),
                vector=vector,
                payload={
                    "source": source,
                    "chunk": number,
                    "ref": f"{source}#{number}",
                    "text": chunk,
                },
            )
            for number, (chunk, vector) in enumerate(
                zip(chunks, vectors), start=1
            )
        ]

        client.upsert(collection_name=name, points=points, wait=True)

        click.echo(f"  {source}: {len(chunks)} chunk(s)")

    # ---- 4. Report. Running ingest twice must give the same count.
    stored = client.count(collection_name=name, exact=True).count

    click.echo(
        f"\nDone. Collection '{name}' now holds {stored} chunk(s). "
        f"Embedding tokens used: {embedding_tokens}."
    )