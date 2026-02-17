import os
import logging
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

# ─────────────────────────────────────────
#  CONFIG  –  replace these before running
# ─────────────────────────────────────────
TELEGRAM_TOKEN = "8583821348:AAHCK1WkudgP-LOpSVmzsf-_59957fpOjlQ"   # from @BotFather
OMDB_API_KEY   = "611abd8b"         # free key from https://www.omdbapi.com/apikey.aspx

OMDB_BASE_URL  = "http://www.omdbapi.com/"

# ─────────────────────────────────────────
#  LOGGING
# ─────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────
#  OMDB HELPERS
# ─────────────────────────────────────────
def search_movies(title: str, year: str = None, page: int = 1) -> dict:
    """Search movies/series by title (and optional year). Returns list of results."""
    params = {
        "apikey": OMDB_API_KEY,
        "s": title,
        "page": page,
    }
    if year:
        params["y"] = year
    resp = requests.get(OMDB_BASE_URL, params=params, timeout=10)
    return resp.json()


def get_movie_details(imdb_id: str) -> dict:
    """Fetch full details for a specific IMDB ID."""
    params = {
        "apikey": OMDB_API_KEY,
        "i": imdb_id,
        "plot": "full",
    }
    resp = requests.get(OMDB_BASE_URL, params=params, timeout=10)
    return resp.json()


def format_movie_card(movie: dict) -> str:
    """Build a nicely formatted movie info card."""
    ratings = movie.get("Ratings", [])
    rating_str = ""
    for r in ratings:
        if r["Source"] == "Internet Movie Database":
            rating_str += f"⭐ IMDb: {r['Value']}\n"
        elif r["Source"] == "Rotten Tomatoes":
            rating_str += f"🍅 Rotten Tomatoes: {r['Value']}\n"
        elif r["Source"] == "Metacritic":
            rating_str += f"🎭 Metacritic: {r['Value']}\n"

    mtype = movie.get("Type", "movie").capitalize()
    seasons = f"\n📺 Seasons: {movie['totalSeasons']}" if movie.get("totalSeasons") else ""

    card = (
        f"🎬 *{movie.get('Title', 'N/A')}* ({movie.get('Year', 'N/A')})\n\n"
        f"📌 Type: {mtype}{seasons}\n"
        f"🌍 Country: {movie.get('Country', 'N/A')}\n"
        f"🗣 Language: {movie.get('Language', 'N/A')}\n"
        f"⏱ Runtime: {movie.get('Runtime', 'N/A')}\n"
        f"🎭 Genre: {movie.get('Genre', 'N/A')}\n"
        f"🎬 Director: {movie.get('Director', 'N/A')}\n"
        f"✍️ Writer: {movie.get('Writer', 'N/A')}\n"
        f"🌟 Cast: {movie.get('Actors', 'N/A')}\n\n"
        f"📊 Ratings:\n{rating_str if rating_str else 'N/A'}\n"
        f"🏆 Awards: {movie.get('Awards', 'N/A')}\n\n"
        f"📖 *Plot:*\n{movie.get('Plot', 'N/A')}\n\n"
        f"🆔 IMDb ID: `{movie.get('imdbID', 'N/A')}`\n"
        f"🔗 [View on IMDb](https://www.imdb.com/title/{movie.get('imdbID', '')})"
    )
    return card


# ─────────────────────────────────────────
#  COMMAND HANDLERS
# ─────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome = (
        "👋 *Welcome to Movie Bot!* 🎬\n\n"
        "I can help you find information about movies and web series.\n\n"
        "📌 *How to search:*\n"
        "Simply send me a movie/series name, or use this format:\n"
        "`Movie Name Year`\n"
        "Example: `Inception 2010`\n\n"
        "🔍 *Commands:*\n"
        "/start – Show this message\n"
        "/help  – How to use the bot\n"
        "/search <name> – Search movie/series\n"
        "/search <name> <year> – Search with year filter\n\n"
        "Just type a movie name to get started! 🚀"
    )
    await update.message.reply_text(welcome, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "🆘 *Help & Usage Guide*\n\n"
        "*Search Methods:*\n"
        "1️⃣ Just type a movie name:\n"
        "   `Avengers`\n\n"
        "2️⃣ Type name + year:\n"
        "   `Avengers 2012`\n\n"
        "3️⃣ Use /search command:\n"
        "   `/search Dark Knight 2008`\n\n"
        "*Tips:*\n"
        "• For web series, just type the series name\n"
        "• Adding the year gives more accurate results\n"
        "• After searching, tap a result to see full details\n"
        "• Use the IMDb link to find streaming options\n\n"
        "*Example searches:*\n"
        "• `Breaking Bad`\n"
        "• `The Godfather 1972`\n"
        "• `Money Heist 2017`\n"
        "• `/search Stranger Things`"
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")


# ─────────────────────────────────────────
#  CORE SEARCH LOGIC
# ─────────────────────────────────────────
async def perform_search(update: Update, context: ContextTypes.DEFAULT_TYPE,
                         query: str, year: str = None):
    """Shared search logic used by both text messages and /search command."""
    msg = await update.message.reply_text("🔍 Searching, please wait...")

    data = search_movies(query, year)

    if data.get("Response") == "False":
        error = data.get("Error", "No results found.")
        await msg.edit_text(
            f"❌ *{error}*\n\n"
            "Try:\n• Checking the spelling\n• Using fewer words\n• Adding/removing the year",
            parse_mode="Markdown",
        )
        return

    results = data.get("Search", [])
    total   = int(data.get("totalResults", len(results)))

    # Build inline keyboard – one button per result
    keyboard = []
    for item in results[:8]:   # Show max 8 per page
        label = f"{item['Title']} ({item['Year']}) – {item['Type'].capitalize()}"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"movie:{item['imdbID']}")])

    # Navigation buttons if multiple pages exist
    nav_row = []
    context.user_data["last_query"] = query
    context.user_data["last_year"]  = year
    context.user_data["last_page"]  = 1

    if total > 10:
        nav_row.append(InlineKeyboardButton("Next Page ➡️", callback_data="page:2"))
    if nav_row:
        keyboard.append(nav_row)

    reply_markup = InlineKeyboardMarkup(keyboard)
    header = (
        f"🎬 Found *{total}* result(s) for *{query}*"
        + (f" ({year})" if year else "")
        + "\n\nTap a title for full details 👇"
    )
    await msg.edit_text(header, reply_markup=reply_markup, parse_mode="Markdown")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle plain text messages as movie searches."""
    text  = update.message.text.strip()
    parts = text.rsplit(" ", 1)

    # If last word looks like a year (4 digits), split it off
    if len(parts) == 2 and parts[1].isdigit() and len(parts[1]) == 4:
        query, year = parts[0], parts[1]
    else:
        query, year = text, None

    await perform_search(update, context, query, year)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/search <title> [year]"""
    if not context.args:
        await update.message.reply_text(
            "⚠️ Please provide a title.\nExample: `/search Inception 2010`",
            parse_mode="Markdown",
        )
        return

    args  = context.args
    year  = None

    # If last arg is a 4-digit year, extract it
    if args[-1].isdigit() and len(args[-1]) == 4:
        year = args[-1]
        args = args[:-1]

    query = " ".join(args)
    await perform_search(update, context, query, year)


# ─────────────────────────────────────────
#  CALLBACK HANDLERS (button taps)
# ─────────────────────────────────────────
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    # ── Movie detail view ─────────────────
    if data.startswith("movie:"):
        imdb_id = data.split(":", 1)[1]
        await query.edit_message_text("⏳ Loading details...")

        movie = get_movie_details(imdb_id)

        if movie.get("Response") == "False":
            await query.edit_message_text("❌ Could not load details. Try again.")
            return

        card = format_movie_card(movie)

        # Back button
        keyboard = [[InlineKeyboardButton("🔙 Back to Results", callback_data="back")]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        # Send poster if available
        poster = movie.get("Poster", "N/A")
        if poster and poster != "N/A":
            try:
                await context.bot.send_photo(
                    chat_id=query.message.chat_id,
                    photo=poster,
                    caption=card,
                    parse_mode="Markdown",
                    reply_markup=reply_markup,
                )
                await query.message.delete()
                return
            except Exception:
                pass   # Fall through to text-only card

        await query.edit_message_text(card, parse_mode="Markdown",
                                       reply_markup=reply_markup,
                                       disable_web_page_preview=False)

    # ── Pagination ─────────────────────────
    elif data.startswith("page:"):
        page  = int(data.split(":", 1)[1])
        q     = context.user_data.get("last_query", "")
        yr    = context.user_data.get("last_year")

        results_data = search_movies(q, yr, page)
        results      = results_data.get("Search", [])
        total        = int(results_data.get("totalResults", 0))

        keyboard = []
        for item in results[:8]:
            label = f"{item['Title']} ({item['Year']}) – {item['Type'].capitalize()}"
            keyboard.append([InlineKeyboardButton(label, callback_data=f"movie:{item['imdbID']}")])

        nav_row = []
        if page > 1:
            nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"page:{page-1}"))
        if page * 10 < total:
            nav_row.append(InlineKeyboardButton("Next ➡️", callback_data=f"page:{page+1}"))
        if nav_row:
            keyboard.append(nav_row)

        context.user_data["last_page"] = page
        reply_markup = InlineKeyboardMarkup(keyboard)
        header = (
            f"🎬 Results for *{q}*"
            + (f" ({yr})" if yr else "")
            + f" – Page {page}\n\nTap a title for full details 👇"
        )
        await query.edit_message_text(header, reply_markup=reply_markup, parse_mode="Markdown")

    # ── Back to results ────────────────────
    elif data == "back":
        q    = context.user_data.get("last_query", "")
        yr   = context.user_data.get("last_year")
        page = context.user_data.get("last_page", 1)

        results_data = search_movies(q, yr, page)
        results      = results_data.get("Search", [])
        total        = int(results_data.get("totalResults", 0))

        keyboard = []
        for item in results[:8]:
            label = f"{item['Title']} ({item['Year']}) – {item['Type'].capitalize()}"
            keyboard.append([InlineKeyboardButton(label, callback_data=f"movie:{item['imdbID']}")])

        if total > 10 and page == 1:
            keyboard.append([InlineKeyboardButton("Next Page ➡️", callback_data="page:2")])

        reply_markup = InlineKeyboardMarkup(keyboard)
        header = (
            f"🎬 Found *{total}* result(s) for *{q}*"
            + (f" ({yr})" if yr else "")
            + "\n\nTap a title for full details 👇"
        )
        await query.edit_message_text(header, reply_markup=reply_markup, parse_mode="Markdown")


# ─────────────────────────────────────────
#  ERROR HANDLER
# ─────────────────────────────────────────
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Exception while handling update:", exc_info=context.error)


# ─────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start",  start))
    app.add_handler(CommandHandler("help",   help_command))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(error_handler)

    print("🤖 Movie Bot is running... Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()