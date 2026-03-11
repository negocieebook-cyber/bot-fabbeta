"""
Utilitário para descobrir seu TELEGRAM_CHAT_ID
Passos:
  1. Abra o Telegram e envie qualquer mensagem para @fabriqbeta_bot
  2. Execute este script: python get_chat_id.py
  3. Copie o Chat ID que aparecer e cole no arquivo .env
"""
import asyncio
from telegram import Bot

BOT_TOKEN = "8531551406:AAFj5I-WiKCVbu61HQcalqMH2rmbHBOMvQY"


async def main():
    bot = Bot(token=BOT_TOKEN)
    print("Buscando atualizacoes do bot...")
    print("(Certifique-se de ter enviado uma mensagem para @fabriqbeta_bot no Telegram)\n")

    updates = await bot.get_updates()

    if not updates:
        print("Nenhuma mensagem encontrada!")
        print("Por favor, abra o Telegram e envie qualquer mensagem para @fabriqbeta_bot")
        print("Depois execute este script novamente.")
        return

    chat_ids_seen = set()
    for update in updates:
        if update.message:
            chat_id = update.message.chat_id
            username = update.message.from_user.username or "N/A"
            first_name = update.message.from_user.first_name or "N/A"
            text = update.message.text or ""

            if chat_id not in chat_ids_seen:
                chat_ids_seen.add(chat_id)
                print(f"Chat ID encontrado: {chat_id}")
                print(f"  Usuario: @{username}")
                print(f"  Nome: {first_name}")
                print(f"  Mensagem: {text[:50]}")
                print()

    if chat_ids_seen:
        print("=" * 40)
        print("Copie o Chat ID acima e cole no arquivo .env")
        print("Na linha: TELEGRAM_CHAT_ID=<seu_chat_id>")


if __name__ == "__main__":
    asyncio.run(main())
