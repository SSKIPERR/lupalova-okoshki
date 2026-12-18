import datetime
import json
import os
import time

from telegram_api import send_message, CHAT_ID

MESSAGE_TEXT = os.environ.get(
    "MORNING_MESSAGE",
    "Доброе утро! Жду свободные окошки на сегодня — пришлите имя и время. "
    "Отправляйте окошки одним сообщением, пожалуйста 🙏",
)

STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state", "last_question.json")

# часовой пояс Москвы (UTC+3, без перевода времени) — по нему считаем «сегодня»
MSK = datetime.timezone(datetime.timedelta(hours=3))


def already_asked_today(now):
    """True, если вопрос уже отправлялся сегодня (по московской дате).
    Защита от дублей: утренний вопрос могут запускать сразу два источника —
    внешний планировщик (точно в 9:00) и резервное расписание GitHub.
    Второй запуск в тот же день не должен слать вопрос повторно."""
    if not os.path.exists(STATE_PATH):
        return False
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            state = json.load(f)
        ts = state.get("ts")
        if not ts:
            return False
        prev_day = datetime.datetime.fromtimestamp(ts, MSK).date()
        today = now.date()
        return prev_day == today
    except (ValueError, OSError):
        return False


def main():
    now = datetime.datetime.now(MSK)
    target = now.replace(hour=9, minute=0, second=0, microsecond=0)
    if target - datetime.timedelta(minutes=15) <= now < target:
        time.sleep((target - now).total_seconds())
        now = datetime.datetime.now(MSK)

    if not target <= now < target + datetime.timedelta(minutes=1):
        print("Не 09:00 по Москве — вопрос не отправляю.")
        return

    if already_asked_today(now):
        print("Вопрос уже отправлен сегодня — пропускаю (защита от дублей).")
        return

    if datetime.datetime.now(MSK) >= target + datetime.timedelta(minutes=1):
        print("Минута отправки прошла — вопрос не отправляю.")
        return
    resp = send_message(MESSAGE_TEXT)
    message_id = resp.get("result", {}).get("message_id")
    state = {"ts": time.time(), "chat_id": CHAT_ID, "message_id": message_id}
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print("question sent, state saved:", state)


if __name__ == "__main__":
    main()
