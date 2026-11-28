
import click
import time
import json
import re
from pathlib import Path
import tiktoken

MAX_HISTORY_TOKENS = 3000

# Use a general-purpose encoding for estimating conversation tokens.
encoding = tiktoken.get_encoding("cl100k_base")

SESSION_DIR = Path(__file__).resolve().parent / "sessions"
SESSION_DIR.mkdir(exist_ok=True)

def count_history_tokens(messages):
    """
    Estimate the total tokens in conversation history.
    One future improvement: You can make token counting provider-specific so GPT and 
    Claude use their respective token-counting mechanisms rather than a shared approximation.

    """

    total_tokens = 0

    for message in messages:
        content = message.get("content", "")

        total_tokens += len(encoding.encode(content))

        # Approximate overhead for message formatting.
        total_tokens += 4

    return total_tokens

def trim_conversation_history(messages):
    """
    Remove the oldest complete user-assistant turns
    when conversation history exceeds the token limit.
    """
    if not messages:
        return 0

    # Pin the first user message and its assistant response.
    if (
        len(messages) >= 2
        and messages[0]["role"] == "user"
        and messages[1]["role"] == "assistant"
    ):
        pinned_messages = messages[:2]
        remaining_messages = messages[2:]

    else:
        # First assistant response may not exist yet.
        pinned_messages = messages[:1]
        remaining_messages = messages[1:]

    current_tokens = count_history_tokens(messages)

    while current_tokens > MAX_HISTORY_TOKENS:

        # Find the oldest complete user-assistant exchange.
        if (
            len(remaining_messages) >= 2
            and remaining_messages[0]["role"] == "user"
            and remaining_messages[1]["role"] == "assistant"
        ):
            # Remove the oldest complete turn.
            del remaining_messages[:2]

            current_tokens = count_history_tokens(pinned_messages + remaining_messages)

        else:
            # Avoid deleting an incomplete exchange.
            break
    # Rebuild the conversation with the first message pinned.
    messages[:] = pinned_messages + remaining_messages

    return current_tokens

def get_session_path(name):
    """
    Validate the session name and return its JSON file path.
    """

    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(
            "Session name can contain only letters, numbers, "
            "hyphens, and underscores."
        )

    return SESSION_DIR / f"{name}.json"

def save_session(name, messages, model):
    """
    Save conversation history to a JSON file.
    """

    session_path = get_session_path(name)

    session_data = {
        "model": model,
        "messages": messages
    }

    with open(session_path, "w", encoding="utf-8") as file:
        json.dump(session_data, file, indent=4)

    return session_path

def load_session(name):
    """
    Load conversation history from a JSON file.
    """

    session_path = get_session_path(name)

    if not session_path.exists():
        raise FileNotFoundError(
            f"Session '{name}' does not exist."
        )

    with open(session_path, "r", encoding="utf-8") as file:
        session_data = json.load(file)

    # Validate the loaded conversation.
    loaded_messages = session_data.get("messages")

    if not isinstance(loaded_messages, list):
        raise ValueError("Invalid session file: messages must be a list.")

    for message in loaded_messages:
        if (
            not isinstance(message, dict)
            or message.get("role") not in ("user", "assistant")
            or not isinstance(message.get("content"), str)
        ):
            raise ValueError("Invalid session file: malformed message.")

    return session_data


def run_chat(model, models, ask_llm):
    """
    Start an interactive chat session using the selected model.

    model: Selected model key.
    models: Existing MODELS dictionary from desk.py.
    ask_llm: Existing model-routing function from desk.py.
    """

    messages = []
    total_input_tokens = 0
    total_output_tokens = 0
    total_tokens = 0

    model_name = models[model]["name"]

    click.echo("\n" + "=" * 50)
    click.echo("Welcome to Desk Chat")
    click.echo(f"Selected model: {model_name}")
    click.echo("=" * 50)

    click.echo("Type exit to end the conversation.\n")

    chat_active = True

    while chat_active:

        try:
            user_message = click.prompt(
                "You",
                prompt_suffix=": ",
                default="",
                show_default=False
            ).strip()

        except (EOFError, KeyboardInterrupt):
            click.echo("\nExiting Desk Chat.")
            chat_active = False
            break

        if not user_message:
            continue

        if user_message.lower() == "exit":
            click.echo("Goodbye!")
            chat_active = False
            break

        # Handle slash commands.
        if user_message.startswith("/"):

            command_parts = user_message.split(maxsplit=1)

            command = command_parts[0].lower()
            argument = command_parts[1].strip() if len(command_parts) > 1 else ""

            # /reset
            if command == "/reset":

                messages.clear()

                total_input_tokens = 0
                total_output_tokens = 0
                total_tokens = 0

                click.echo("Conversation history has been cleared.\n")
                continue

            # /save <name>
            elif command == "/save":

                if not argument:
                    click.echo("Usage: /save <name>\n")
                    continue

                try:
                    session_path = save_session(
                        argument,
                        messages,
                        model
                    )

                    click.echo(
                        f"Conversation saved successfully: {session_path}\n"
                    )

                except (ValueError, OSError) as error:
                    click.echo(f"Save error: {error}\n", err=True)

                continue

            # /load <name>
            elif command == "/load":

                if not argument:
                    click.echo("Usage: /load <name>\n")
                    continue

                try:
                    session_data = load_session(argument)
            
                    # Append saved messages to the current conversation.                    
                    messages.extend(session_data["messages"])

                    saved_model = session_data.get("model", "unknown")

                    click.echo(
                        f"Conversation '{argument}' loaded successfully."
                    )

                    click.echo(f"Saved model: {saved_model}")
                    click.echo(f"Active model: {model}\n")

                    # Reset token counters for the current chat session.
                    total_input_tokens = 0
                    total_output_tokens = 0
                    total_tokens = 0

                except (ValueError, OSError, json.JSONDecodeError) as error:
                    click.echo(f"Load error: {error}\n", err=True)

                continue

            else:
                click.echo(f"Unknown command: {command}\n")
                continue

        # Add the user's message to conversation history.
        messages.append({
            "role": "user",
            "content": user_message
        })

        # Trim old conversation turns if the token limit is exceeded.
        current_tokens = trim_conversation_history(messages)

        click.echo(
            f"\n[Conversation history: {current_tokens}/{MAX_HISTORY_TOKENS} tokens]"
        )        

        click.echo("\nDesk: ", nl=False)

        start_time = time.perf_counter()

        try:
            # Send the complete conversation history.
            result = ask_llm(
                messages,
                model,
                stream=True
            )

            # The provider has completed the response.
            assistant_message = result["answer"]

            # Save the assistant's response for the next turn.
            messages.append({
                "role": "assistant",
                "content": assistant_message
            })

            elapsed = time.perf_counter() - start_time

            # Per-turn token usage.
            input_tokens = result["input_tokens"]
            output_tokens = result["output_tokens"]
            turn_tokens = input_tokens + output_tokens

            # Update running session totals.
            total_input_tokens += input_tokens
            total_output_tokens += output_tokens
            total_tokens += turn_tokens
            
            # Display horizontal footer.
            click.echo("\n")
            click.echo("-" * 100)

            click.echo(
                f"Turn: Input {input_tokens} | "
                f"Output {output_tokens} | "
                f"Total {turn_tokens} tokens | "
                f"Latency: {elapsed:.2f}s"
                f"\n"
                f"Session: Input {total_input_tokens} | "
                f"Output {total_output_tokens} | "
                f"Total {total_tokens} tokens"                                
            )

            click.echo("-" * 100)
            click.echo()

        except Exception as error:

            # Remove the unanswered user message.
            # Do not leave an incomplete exchange in history.
            messages.pop()

            click.echo(f"\nError: {error}", err=True)
            click.echo("Please try again.\n", err=True)
