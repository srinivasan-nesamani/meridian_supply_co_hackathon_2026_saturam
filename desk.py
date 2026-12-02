import click
from providers import (
    MODELS,
    calculate_cost,
    ask_azure_gpt_6_2,
    ask_bedrock_sonnet_5_5,
)
from desk_extract.extract import extract as extract_command
from desk_chat import run_chat
from desk_ingest.rag import ingest as ingest_command
from desk_ingest.retrieval import (
    NOT_IN_DOCUMENTS,
    build_rag_prompt,
    print_retrieved_chunks,
    retrieve,
)

# for new models add the appropriate function entry here
# model naming syntax: ask_{provider}_{model}
MODEL_FUNCTIONS = {
    ("azure", "gpt_6_2"): ask_azure_gpt_6_2,
    ("bedrock", "sonnet_5_5"): ask_bedrock_sonnet_5_5,
}

def ask_llm(question, model, temperature=None, stream=False):
    """Route the question to the selected LLM."""

    provider = MODELS[model]["provider"]

    function = MODEL_FUNCTIONS.get((provider, model))

    if function is None:
        raise click.ClickException(
            f"Unsupported provider/model combination: {provider}/{model}"
        )
    if (temperature is not None and not MODELS[model]["temperature_supported"]):
        raise click.ClickException(
            f"Custom temperature is not supported by {MODELS[model]['name']}."
        )

    result = function(question, model, temperature, stream=stream)

    result["cost"] = calculate_cost(
        result["input_tokens"],
        result["output_tokens"],
        model
    )

    return result


@click.group()
def cli():
    """Desk - A multi-model command-line AI assistant."""
    pass


@cli.command()
@click.argument("question", nargs=-1, required=True)
@click.option(
    "--model",
    "-m",
    type=click.Choice(["gpt_6_2", "sonnet_5_5"], case_sensitive=False),
    help="Select model: gpt_6_2 or sonnet_5_5."
)
@click.option(
    "--temperature",
    "-t",
    type=click.FloatRange(min=0.0, max=1.0),
    default=None,
    show_default=True,
    help="Set model temperature (only supported by compatible models)."
)
@click.option(
    "--no-rag",
    is_flag=True,
    help="Skip document retrieval and ask the model directly."
)
@click.option(
    "--debug",
    is_flag=True,
    help="Print the retrieved chunks and their similarity scores."
)
def ask(question, model, temperature, no_rag, debug):
    """Ask Desk a question, answered from the policy documents."""

    user_question = " ".join(question)

    # Ask the user to select a model if not supplied
    if model is None:
        click.echo("\nSelect an AI model:\n")

        model = click.prompt(
            "Enter your choice",
            type=click.Choice(
                ["gpt_6_2", "sonnet_5_5"],
                case_sensitive=False
            ),
            show_choices=True
        )

    model = model.lower()

    model_name = MODELS[model]["name"]

    click.echo(f"\nSelected model: {model_name}")
    if temperature is not None:
        click.echo(f"Temperature    : {temperature}")

    # What is actually sent to the model.
    prompt = user_question
    retrieved_count = None

    if no_rag:
        click.echo("Retrieval      : off (--no-rag)")
    else:
        click.echo("Searching the policy documents...\n")

        hits = retrieve(user_question)
        retrieved_count = len(hits)

        if debug:
            print_retrieved_chunks(hits)

        if not hits:
            # Nothing stored at all, so there is nothing to answer from.
            click.echo("\nDesk:")
            click.echo(NOT_IN_DOCUMENTS)
            return

        prompt = build_rag_prompt(user_question, hits)

    click.echo("Sending request...\n")

    result = ask_llm(prompt, model, temperature)

    click.echo("\nDesk:")
    click.echo(result["answer"])

    click.echo("\n" + "-" * 45)
    click.echo("Usage Summary")
    click.echo("-" * 45)

    click.echo(f"Model          : {model_name}")
    if retrieved_count is not None:
        click.echo(f"Chunks used    : {retrieved_count}")
    click.echo(f"Input tokens   : {result['input_tokens']}")
    click.echo(f"Output tokens  : {result['output_tokens']}")
    click.echo(f"Latency        : {result['latency']:.2f} seconds")
    click.echo(f"Estimated cost : ${result['cost']:.6f} USD")

    click.echo("-" * 45)


@cli.command()
@click.option(
    "--model",
    "-m",
    type=click.Choice(
        ["gpt_6_2", "sonnet_5_5"],
        case_sensitive=False
    ),
    help="Select model: gpt_6_2 or sonnet_5_5."
)
@click.option(
    "--no-rag",
    is_flag=True,
    help="Start with document retrieval off (toggle later with /rag)."
)
@click.option(
    "--debug",
    is_flag=True,
    help="Print retrieved chunks and scores each turn (toggle with /debug)."
)
def chat(model, no_rag, debug):
    """Start an interactive chat with Desk, answered from the policy documents."""

    # Ask the user to select a model if not supplied.
    if model is None:
        click.echo("\nSelect an AI model:\n")

        model = click.prompt(
            "Enter your choice",
            type=click.Choice(
                ["gpt_6_2", "sonnet_5_5"],
                case_sensitive=False
            ),
            show_choices=True
        )

    model = model.lower()

    run_chat(model, MODELS, ask_llm, use_rag=not no_rag, debug=debug)

cli.add_command(extract_command)
cli.add_command(ingest_command)

if __name__ == "__main__":
    cli()