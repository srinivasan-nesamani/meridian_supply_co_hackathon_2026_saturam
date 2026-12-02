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
def chat(model):
    """Start an interactive chat with Desk."""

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

    run_chat(model, MODELS, ask_llm)

cli.add_command(extract_command)
cli.add_command(ingest_command)

if __name__ == "__main__":
    cli()
