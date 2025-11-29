import os
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from tools import get_all_shoes
from agent_setup import run_research

load_dotenv()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Hi Sahar! 👟\n"
        "I can research topics *and* check your Google Sheet for new shoes.\n"
        "Use /check_shoes to look for new shoes."
    )


async def check_shoes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /check_shoes:
    - Reads the full sheet
    - Asks how many shoes to show
    """
    user = update.effective_user

    shoes = get_all_shoes()
    if not shoes:
        await update.message.reply_text("Your sheet doesn't have any shoes yet 😅")
        return

    # Store the full list in user_data for the next message
    context.user_data["pending_shoes"] = shoes

    count = len(shoes)
    await update.message.reply_text(
        f"Hey {user.first_name or 'Sahar'}, I found {count} shoes in your sheet.\n"
        f"How many do you want me to send you? (e.g. '1', 'first', '3')"
    )


def _parse_how_many(text: str, max_n: int) -> int:
    """
    Parse user answer like '1', 'first', '3 shoes', etc.
    Very simple parser.
    """
    text = text.strip().lower()
    if "first" in text:
        return 1
    for token in text.split():
        if token.isdigit():
            n = int(token)
            if n > 0:
                return min(n, max_n)
    return 1


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Generic message handler.
    - If pending_shoes exists: interpret the message as "how many?"
    - Otherwise: send the message to the research agent.
    """
    text = update.message.text

    # User is answering how many shoes they want
    if "pending_shoes" in context.user_data:
        shoes = context.user_data["pending_shoes"]
        max_n = len(shoes)
        n = _parse_how_many(text, max_n)

        subset = shoes[:n]

        lines = [f"Here are the first {n} shoes:"]
        for i, shoe in enumerate(subset, start=1):
            name = shoe.get("Name", f"Shoe {i}")
            url = shoe.get("Url", "")
            price = shoe.get("Price", "")
            rating = shoe.get("Rating", "")
            lines.append(
                f"{i}. {name} | {price} | {rating}⭐\n{url}"
            )

        reply = "\n\n".join(lines)

        # Save "current_shoe" only if exactly one is chosen
        if n == 1:
            context.user_data["current_shoe"] = subset[0]
        else:
            # If you want, you could store the whole list instead
            context.user_data.pop("current_shoe", None)

        # We’re done with pending_shoes for now
        del context.user_data["pending_shoes"]

        await update.message.reply_text(reply)

        # If exactly one shoe, ask the follow-up question
        if n == 1:
            await update.message.reply_text(
                "\nDo you have any questions about this shoe? "
                "I can also check online reviews or compare it with other running shoes."
            )
        return


    # If we have a current shoe selected, treat the message as a question about it
    if "current_shoe" in context.user_data:
        shoe = context.user_data["current_shoe"]
        try:
            research_response = run_research(query=text, shoe=shoe)
            await update.message.reply_text(research_response.summary)
        except Exception as e:
            print("Error in handle_message (shoe context):", repr(e))
            await update.message.reply_text(f"Error while running research: {e}")
        return

    # Otherwise: normal research query
    try:
        research_response = run_research(query=text, shoe=None)
        await update.message.reply_text(research_response.summary)
    except Exception as e:
        print("Error in handle_message:", repr(e))
        await update.message.reply_text(f"Error while running research: {e}")


def main():
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN not set")

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("check_shoes", check_shoes))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_message,
        )
    )

    app.run_polling()


if __name__ == "__main__":
    main()