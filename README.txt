DISCORD MESSAGE MANAGER

1) Install Python 3.10 or newer.
2) Open a terminal in this folder.
3) Install the dependency:
       python -m pip install -r requirements.txt
4) Run the app:
       python discord_message_manager.py
5) Paste your Discord BOT token in the Token field and click Connect.
6) Select up to five listed text channels, enter a message, and click Send.

IMPORTANT
- Create a bot in the Discord Developer Portal and invite it to the server(s).
- Give it View Channel and Send Messages permissions only where appropriate.
- Use the BOT token, never your personal Discord account token.
- The token is only held in memory while the app runs; it is not saved to disk.
- This app shows channels where the bot can view and send messages. It does not
  bypass permissions or send to DMs.
- Each send requires confirmation, is limited to five selected channels, and
  has a cooldown. Message mentions are disabled to avoid accidental pings.
