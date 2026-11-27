
import os
import json
import time
import click
import boto3

from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI, APITimeoutError, RateLimitError
from botocore.exceptions import (
    ClientError,
    BotoCoreError,
    NoCredentialsError,
    ReadTimeoutError,
    ConnectTimeoutError
)

# Load .env from the project directory
load_dotenv(Path(__file__).resolve().parent / ".env")

MAX_ATTEMPTS = 3

SYSTEM_PROMPT = """
You are Desk, a helpful AI assistant.
Your job is to answer questions clearly and accurately.
Help users with general knowledge, programming,
technical explanations, and problem-solving.
"""

# Model configuration
MODELS = {
    "gpt_6_2": {
        "name": "GPT-6.2 Sol",
        "provider": "azure",
        "model_id": os.getenv("GPT_MODEL", "gpt-6.2-sol"),
        "input": os.getenv("GPT_6_2_INPUT_COST_PER_1M", "0"),
        "output": os.getenv("GPT_6_2_OUTPUT_COST_PER_1M", "0"),
        "temperature_supported": False
    },
    "sonnet_5_5": {
        "name": "Claude Sonnet 5.5",
        "provider": "bedrock",
        "model_id": os.getenv(
            "AWS_MODEL_ID_SONNET_5_5",
            "global.anthropic.claude-sonnet-5-5"
        ),
        "input": os.getenv("SONNET_5_5_INPUT_COST_PER_1M", "0"),
        "output": os.getenv("SONNET_5_5_OUTPUT_COST_PER_1M", "0"),
        "temperature_supported": False
    }
}


def calculate_cost(input_tokens, output_tokens, model):
    """Calculate estimated model cost."""

    input_rate = float(MODELS[model]["input"])
    output_rate = float(MODELS[model]["output"])

    input_cost = (input_tokens / 1_000_000) * input_rate
    output_cost = (output_tokens / 1_000_000) * output_rate

    return input_cost + output_cost

def ask_azure_gpt_6_2(question, model, temperature):
    """Send a request to Azure AI Foundry."""

    endpoint = os.getenv("AZURE_GPT_6_2_ENDPOINT")
    api_key = os.getenv("GPT_6_2_API_KEY")

    if not endpoint or not api_key:
        raise click.ClickException(
            "Azure endpoint or API key is missing."
        )

    client = OpenAI(
        base_url=endpoint,
        api_key=api_key,
        timeout=300.0,
        max_retries=0
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            start_time = time.perf_counter()

            request_params = {
                "model":MODELS[model]["model_id"],
                "instructions":SYSTEM_PROMPT,
                "input":question
            }

            if MODELS[model]["temperature_supported"]:
                request_params["temperature"] = temperature

            response = client.responses.create(**request_params)

            latency = time.perf_counter() - start_time

            usage = response.usage
            input_tokens = usage.input_tokens if usage else 0
            output_tokens = usage.output_tokens if usage else 0

            return {
                "answer": response.output_text or "",
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "latency": latency
            }

        except (APITimeoutError, RateLimitError) as error:
            if attempt == MAX_ATTEMPTS:
                raise click.ClickException(
                    f"Azure request failed after {MAX_ATTEMPTS} "
                    f"attempts: {error}"
                )

            wait_time = 2 ** (attempt - 1)

            click.echo(
                f"{type(error).__name__}. Retrying in "
                f"{wait_time} seconds...",
                err=True
            )

            time.sleep(wait_time)

        except Exception as error:
            raise click.ClickException(
                f"Azure API error: {error}"
            )


def ask_bedrock_sonnet_5_5(question, model, temperature):
    """Send a request to AWS Bedrock."""

    region = os.getenv(
        "AWS_DEFAULT_REGION_SONNET_5_5",
        "us-east-1"
    )

    model_id = MODELS[model]["model_id"]

    # Use boto3's default AWS credential chain
    bedrock = boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=boto3.session.Config(
            connect_timeout=10,
            read_timeout=60,
            retries={"max_attempts": 1}
        )
    )

    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 2048,
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": question
                    }
                ]
            }
        ]
    }

    if MODELS[model]["temperature_supported"]:
        request_body["temperature"] = temperature

    retryable_errors = {
        "ThrottlingException",
        "TooManyRequestsException",
        "ServiceUnavailableException",
        "ModelTimeoutException",
        "InternalServerException"
    }

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            start_time = time.perf_counter()

            response = bedrock.invoke_model(
                modelId=model_id,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(request_body)
            )

            result = json.loads(response["body"].read())

            latency = time.perf_counter() - start_time

            # Extract generated text
            answer = "\n".join(
                block["text"]
                for block in result.get("content", [])
                if block.get("type") == "text"
            )

            # Extract token usage
            usage = result.get("usage", {})

            return {
                "answer": answer or "(No text response)",
                "input_tokens": usage.get("input_tokens", 0),
                "output_tokens": usage.get("output_tokens", 0),
                "latency": latency
            }

        except (ClientError, ReadTimeoutError, ConnectTimeoutError) as error:

            if isinstance(error, ClientError):
                error_code = error.response.get(
                    "Error", {}
                ).get("Code", "Unknown")

                if error_code not in retryable_errors:
                    raise click.ClickException(
                        f"AWS Bedrock error ({error_code}): {error}"
                    )

            else:
                error_code = type(error).__name__

            if attempt == MAX_ATTEMPTS:
                raise click.ClickException(
                    f"Bedrock request failed after "
                    f"{MAX_ATTEMPTS} attempts: {error}"
                )

            wait_time = 2 ** (attempt - 1)

            click.echo(
                f"{error_code}. Retrying in {wait_time} seconds...",
                err=True
            )

            time.sleep(wait_time)

        except NoCredentialsError:
            raise click.ClickException(
                "AWS credentials not found. Run 'aws configure' "
                "or configure an IAM role/profile."
            )

        except BotoCoreError as error:
            raise click.ClickException(
                f"AWS connection error: {error}"
            )

        except Exception as error:
            raise click.ClickException(
                f"Unexpected Bedrock error: {error}"
            )

# for new models add the appropriate function entry here
# model naming syntax: ask_{provider}_{model}
MODEL_FUNCTIONS = {
    ("azure", "gpt_6_2"): ask_azure_gpt_6_2,
    ("bedrock", "sonnet_5_5"): ask_bedrock_sonnet_5_5,
}

def ask_llm(question, model, temperature=None):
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

    result = function(question, model, temperature)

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
def ask(question, model, temperature):
    """Ask Desk a question."""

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
    click.echo("Sending request...\n")

    result = ask_llm(user_question, model, temperature)

    click.echo("\nDesk:")
    click.echo(result["answer"])

    click.echo("\n" + "-" * 45)
    click.echo("Usage Summary")
    click.echo("-" * 45)

    click.echo(f"Model          : {model_name}")
    click.echo(f"Input tokens   : {result['input_tokens']}")
    click.echo(f"Output tokens  : {result['output_tokens']}")
    click.echo(f"Latency        : {result['latency']:.2f} seconds")
    click.echo(f"Estimated cost : ${result['cost']:.6f} USD")

    click.echo("-" * 45)


if __name__ == "__main__":
    cli()
