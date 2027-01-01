# Privacy

MyPaiOS runs on your own computer. There is no MyPaiOS server, no account with us, and no usage tracking. We never see your data.

## What is kept, and where

Everything below is in the `data/` and `logs/` folders of your own copy.

| What | Why |
|---|---|
| User name and password (stored as a hash) | Sign-in |
| Chats, memories, notes, tasks, documents, calendar | So you find them again |
| Files, pictures and videos you add or make | To show and use them |
| Mail settings, summaries and tags, if you connect a mailbox | The mail features |
| Keys for outside services, if you enter them | To call those services for you |
| Activity log of clicks and typed text, only if you switch it on | Testing |

## What can leave your computer

Only these, and mostly only when you set them up or use them:

- **A cloud AI service**, if you add its address and key: it gets the messages, files and memories used in that chat. With a local model this stays at home.
- **Web search and research:** the search words go to your own SearXNG, or to DuckDuckGo when that does not answer, or to the search service you choose. Pages you open see your internet address.
- **Your mail, calendar, Telegram or other connected service:** what you send or sync there.
- **Ollama and Hugging Face:** the names of models you look up or download.
- **jsdelivr.net:** the browser loads the code for formulas, diagrams, emoji and running Python from there. It sees your internet address, not your content.
- **Voice typing in the browser:** some browsers send the sound to their maker. Choose a local speech model in the settings to avoid that.

Each of these services has its own privacy rules. MyPaiOS has no agreement with them on your behalf.

## Deleting

- You can delete single chats, files, notes and memories in the app.
- An admin can remove a person under **Settings → Users**. Their data in the app is erased with it.
- To erase everything, delete the folder of your copy. Backups you made, and what you sent to outside services, have to be deleted there.

If you run MyPaiOS for other people, you are responsible for their data.
