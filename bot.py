from keep_alive import start_health_server

if __name__ == "__main__":
    if not TOKEN:
        raise ValueError("DISCORD_TOKEN environment variable set nahi hai!")
    start_health_server()
    bot.run(TOKEN)