import datetime
import json
import os
import re
import time

from telegram_api import get_updates, send_message, send_document, CHAT_ID
from render_okoshki import render
from send_question import MSK

BASE = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(BASE, "..", "state")
Q_STATE_PATH = os.path.join(STATE_DIR, "last_question.json")
OFFSET_PATH = os.path.join(STATE_DIR, "offset.json")
COLLECTED_PATH = os.path.join(STATE_DIR, "collected_today.json")
OUT_PATH = os.path.join(BASE, "..", "okoshki.png")

# Все варианты имён (включая сокращения) -> каноничный ключ мастера.
# Добавляй сюда новые сокращения, если мастера начнут писать ещё как-то.
CANON = {
    # Вера — брови и ресницы
    "вера": "вера", "веру": "вера", "вере": "вера", "верочка": "вера", "верочку": "вера",
    # Оля / Ольга — маникюр и педикюр (один человек)
    "оля": "оля", "олю": "оля", "оле": "оля", "оль": "оля",
    "ольга": "оля", "ольгу": "оля", "ольге": "оля",
    "оленька": "оля", "оленьку": "оля",
    # Яна — маникюр и педикюр
    "яна": "яна", "яну": "яна", "яне": "яна", "яночка": "яна", "яночку": "яна",
    # Ирина — маникюр и педикюр
    "ирина": "ирина", "ирину": "ирина", "ирине": "ирина",
    "ира": "ирина", "иру": "ирина", "ире": "ирина",
    "ириша": "ирина", "иришу": "ирина", "иришка": "ирина", "иришку": "ирина",
    "иринка": "ирина", "иринку": "ирина",
    # София — маникюр и педикюр
    "софия": "софия", "софию": "софия", "софии": "софия",
    "софья": "софия", "софью": "софия", "софьи": "софия",
    "соня": "софия", "соню": "софия", "соне": "софия",
    "сонечка": "софия", "сонечку": "софия",
    # Анастасия — маникюр и педикюр
    "анастасия": "анастасия", "анастасию": "анастасия", "анастасии": "анастасия",
    "настя": "анастасия", "настю": "анастасия", "насте": "анастасия",
    "настенька": "анастасия", "настеньку": "анастасия",
    "настюша": "анастасия", "настюшу": "анастасия",
    # Ксения — стрижки и окрашивание
    "ксения": "ксения", "ксению": "ксения", "ксении": "ксения",
    "ксюша": "ксения", "ксюшу": "ксения", "ксюшка": "ксения", "ксюшку": "ксения", "ксю": "ксения",
    # Галя / Галина — стрижки и окрашивание (один человек)
    "галя": "галя", "галю": "галя", "гале": "галя",
    "галина": "галя", "галину": "галя", "галине": "галя",
    "галочка": "галя", "галочку": "галя",
    # Анна — стилист-визажист
    "анна": "анна", "анну": "анна", "анне": "анна",
    "аня": "анна", "аню": "анна", "ане": "анна",
    "анечка": "анна", "анечку": "анна", "аннушка": "анна",
    # Тахмина — стилист по волосам (стрижки/окрашивание)
    "тахмина": "тахмина", "тахмину": "тахмина", "тахмине": "тахмина",
    # Фируза — парикмахер-стилист
    "фируза": "фируза", "фирузу": "фируза", "фирузе": "фируза", "фирузы": "фируза", "фирузой": "фируза",
    # Марина — парикмахер (стрижки/окрашивание)
    "марина": "марина", "марину": "марина", "марине": "марина",
    "мариша": "марина", "маришу": "марина", "маришка": "марина", "маришку": "марина",
    "мариночка": "марина", "мариночку": "марина",
}
# каноничный ключ мастера -> ярлык услуги (как в брифе)
MASTERS = {
    "вера": "БРОВИ · РЕСНИЦЫ",
    "оля": "МАНИКЮР · ПЕДИКЮР",
    "яна": "МАНИКЮР · ПЕДИКЮР",
    "ирина": "МАНИКЮР · ПЕДИКЮР",
    "софия": "МАНИКЮР · ПЕДИКЮР",
    "анастасия": "МАНИКЮР",
    "ксения": "СТРИЖКИ · ОКРАШИВАНИЕ",
    "галя": "СТРИЖКИ · ОКРАШИВАНИЕ",
    "тахмина": "СТРИЖКИ · ОКРАШИВАНИЕ",
    "марина": "СТРИЖКИ · ОКРАШИВАНИЕ",
    "фируза": "СТРИЖКИ · ОКРАШИВАНИЕ",
    "анна": "СТИЛИСТ · ВИЗАЖ",
}
# каноничный ключ мастера -> имя для отображения на сторис
DISPLAY_NAME = {
    "вера": "Вера", "оля": "Ольга", "яна": "Яна",
    "ирина": "Ирина", "софия": "София", "анастасия": "Анастасия",
    "ксения": "Ксения", "галя": "Галина",
    "тахмина": "Тахмина", "марина": "Марина", "анна": "Анна", "фируза": "Фируза",
}

# время: ЧЧ:ММ или ЧЧ.ММ (мастера часто пишут через точку), с диапазоном через тире
TIME_RE = re.compile(r"\d{1,2}[:.]\d{2}(?:\s*[-–—]\s*\d{1,2}[:.]\d{2})?")
NAME_RE = re.compile(r"[А-Яа-яёЁ]+")

# триггеры, по которым можно попросить бота собрать окошки прямо сейчас,
# не дожидаясь автоотправки. Поддерживаем кириллицу, латиницу и слово без слэша,
# потому что Telegram считает «настоящей командой» только латиницу (/okoshki),
# а /окошки кириллицей — нет.
COMMAND_PREFIXES = ("/окошки", "/okoshki", "окошки")

# через сколько минут «тишины» после последнего сообщения с окошками бот сам присылает
# картинку (даём время дописать остальных мастеров). Команда «окошки» шлёт сразу, без ожидания.
SETTLE_AFTER_MIN = 2

NOT_UNDERSTOOD_TEXT = (
    "Я не понял вас 🙈 Напишите имя и свободное время (например: Оля 12:00, 15:00). "
    "Не уверены как — напишите «помощь»."
)
NOTHING_COLLECTED_TEXT = "Пока нет ответов на утренний вопрос про окошки — сторис не собрана."
# подтверждение, что бот принял команду и начал работу (чтобы не гадать, работает ли он)
WORKING_TEXT = "Принял запрос 👍 Собираю свободные окошки, картинка будет через несколько секунд…"

# слова, по которым бот присылает инструкцию
HELP_WORDS = (
    "помощь", "помоги", "команды", "как пользоваться", "как работает",
    "как работать", "инструкция", "справка", "хелп", "help", "/help", "/start",
)
HELP_TEXT = (
    "Как пользоваться ботом «Окошки» 🌸\n"
    "\n"
    "Каждое утро в 9:00 бот спрашивает свободное время на сегодня.\n"
    "\n"
    "Как отвечать:\n"
    "• Имя + время. Пример: Оля 12:00, 15:00\n"
    "• За нескольких — в одном сообщении: через запятую или каждую с новой строки, как удобнее.\n"
    "  Пример: Оля 12:00, 15:00 и Галина 10:00 - 14:00\n"
    "• Время можно через точку (18.00) или двоеточие (18:00).\n"
    "\n"
    "Команды — просто словами, без «/»:\n"
    "• Ошиблись — напишите имя ещё раз с новым временем, оно заменит старое.\n"
    "• Убрать кого-то: убрать Галя\n"
    "• Начать список заново: очисти всё\n"
    "• Нужна картинка прямо сейчас: окошки\n"
    "• Забыли команды: помощь\n"
    "\n"
    "Готовую картинку бот пришлёт сам через пару минут после ответов — её выкладываем в Stories."
)

# слова, которыми просят УБРАТЬ мастера из списка (срабатывает, только если в строке нет времени)
REMOVE_WORDS = {
    "убрать", "убери", "уберите", "убрал", "убрала",
    "удалить", "удали", "удалите", "удалил", "удалила",
    "отмена", "отмени", "отменить", "снять", "сними",
    "нет", "занят", "занята", "занято",
}
# знаки, тоже означающие удаление (если в строке кроме имени только они)
DASH_CROSS = "-—–❌✖🚫×"


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _norm_slot(s):
    """Приводит время к виду ЧЧ:ММ (точку -> двоеточие) и диапазон к 'ЧЧ:ММ - ЧЧ:ММ'."""
    s = s.replace(".", ":")
    s = re.sub(r"\s*[-–—]\s*", " - ", s)
    return s


def parse_message(text):
    """Возвращает список (master_key, [слоты]) найденных в сообщении.

    Границей блока мастера служит следующее слово-имя, которое либо является
    известным мастером (в любом варианте написания), либо стоит в начале строки
    (новый мастер с новой строки). Благодаря этому время НЕ «утекает» от
    незнакомого имени к соседнему мастеру: если кто-то написан именем, которого
    нет в словаре, его блок просто пропускается, но времена не приклеиваются к
    другому. Поддерживает и один мастер на строку, и несколько в одной строке
    ("Оля 12:00 и Ксения 14:00")."""
    found = []
    name_matches = list(NAME_RE.finditer(text))
    boundaries = []
    for m in name_matches:
        word = m.group(0).lower()
        line_start = text.rfind("\n", 0, m.start()) + 1
        before = text[line_start:m.start()]
        is_line_leading = before.strip(" \t.,;:-–—•") == ""
        if word in CANON or is_line_leading:
            boundaries.append((m.start(), word))
    for i, (start, word) in enumerate(boundaries):
        seg_end = boundaries[i + 1][0] if i + 1 < len(boundaries) else len(text)
        key = CANON.get(word)
        if not key:
            # незнакомое имя в начале строки — не приклеиваем его времена к другим
            continue
        segment = text[start:seg_end]
        slots = [_norm_slot(s) for s in TIME_RE.findall(segment)]
        # убрать дубли, сохранив порядок
        seen = set()
        slots = [s for s in slots if not (s in seen or seen.add(s))]
        if slots:
            found.append((key, slots))
    return found


def is_help(text):
    """True, если пользователь просит инструкцию ('помощь', 'команды', '?', и т.п.)."""
    t = text.strip()
    if t in ("?", "??", "???"):
        return True
    low = t.lower().rstrip(" .!?")
    for w in HELP_WORDS:
        if low == w or low.startswith(w + " "):
            return True
        if w.startswith("/") and low.startswith(w):
            return True
    return False


def parse_command(text):
    """Если text начинается с триггера-команды — возвращает (True, остаток), иначе (False, text).

    '/окошки' и '/okoshki' — команда всегда (можно с данными: '/окошки Оля 12:00').
    Слово 'окошки' без слэша считаем командой ТОЛЬКО если это всё сообщение целиком.
    Иначе 'Окошки' первой строкой перед списком ('Окошки\\nМастер Яна 18:00…') — это просто
    заголовок, и такое сообщение разбирается как обычные окошки, а не как команда."""
    t = text.strip()
    low = t.lower()
    for p in COMMAND_PREFIXES:
        if not low.startswith(p):
            continue
        after = t[len(p):]
        if p.startswith("/"):
            # убрать возможный '@имя_бота' сразу после команды
            after = re.sub(r"^@\S+\s*", "", after.lstrip())
            return True, after.strip()
        # бесслэшевое 'окошки' — команда только если после него ничего нет
        if after.strip(" \t.,;:!?@") == "":
            return True, ""
        # после слова есть ещё текст (список) — это не команда, а данные
        continue
    return False, t


def parse_removals(text):
    """Возвращает множество каноничных ключей мастеров, которых просят убрать.
    Срабатывает построчно: в строке есть имя мастера и слово вроде
    'убрать/нет/удалить' (или знак '-' / '❌' рядом с именем), и при этом в строке
    НЕТ времени — иначе это обновление, а не удаление."""
    removals = set()
    for line in text.splitlines():
        if TIME_RE.search(line):
            continue  # есть время — это обновление, не удаление
        low = line.lower()
        present = [w for w in re.findall(r"[а-яёa-z]+", low) if w in CANON]
        if not present:
            continue
        words = set(re.findall(r"[а-яёa-z]+", low))
        is_remove = bool(words & REMOVE_WORDS)
        if not is_remove:
            # знак '-'/'❌' считаем удалением, только если в строке кроме имени(имён)
            # ничего больше нет (чтобы не путать с 'Галя — стрижки')
            leftover = low
            for w in present:
                leftover = leftover.replace(w, " ")
            leftover = leftover.strip()
            if leftover and all(ch in DASH_CROSS or ch.isspace() for ch in leftover):
                is_remove = True
        if is_remove:
            removals |= {CANON[w] for w in present}
    return removals


def wants_clear(text):
    """True, если просят очистить весь список и начать заново
    ('очисти всё', 'сбрось', 'обнули', 'заново', 'с нуля', 'убрать всё')."""
    low = text.lower()
    if re.search(r"чист|сброс|обнул|занов", low):
        return True
    if "с нуля" in low:
        return True
    # 'убрать всё / удали все / убери всех' без конкретного имени
    if re.search(r"убра|убер|удал|снят", low) and re.search(r"\bвс[её]х?\b", low):
        return True
    return False


def _base(key):
    """Каноничное имя мастера без суффикса-номера ('ирина#2' -> 'ирина')."""
    return key.split("#", 1)[0]


def _apply_masters(data, matches):
    """Заносит распарсенных мастеров в data, ЗАМЕНЯЯ прежние записи тех же мастеров
    (сообщение переопределяет их окошки). Если одно имя встречается в сообщении
    несколько раз (например, две Ирины) — сохраняем как отдельные записи
    ('ирина' и 'ирина#2'), обе показываются под своим именем."""
    if not matches:
        return
    bases = {b for b, _ in matches}
    for k in list(data.keys()):
        if _base(k) in bases:
            del data[k]
    counts = {}
    for base, slots in matches:
        counts[base] = counts.get(base, 0) + 1
        key = base if counts[base] == 1 else "{}#{}".format(base, counts[base])
        data[key] = slots


def _apply_removals(data, removals):
    """Удаляет из data всех мастеров с указанными каноничными именами
    (включая их дубли-номера)."""
    if not removals:
        return
    for k in list(data.keys()):
        if _base(k) in removals:
            del data[k]


def render_and_send(collected):
    """Рендерит и отправляет сторис, если есть данные; иначе шлёт уведомление.
    Возвращает True, если реально отправлена картинка."""
    if not collected:
        send_message(NOTHING_COLLECTED_TEXT)
        print("nothing collected, sent fallback text")
        return False

    label_order = []
    by_label = {}
    for key, slots in collected.items():
        label = MASTERS[_base(key)]
        if label not in by_label:
            by_label[label] = []
            label_order.append(label)
        by_label[label].append({"name": DISPLAY_NAME[_base(key)], "slots": slots})

    services = [{"label": label, "masters": by_label[label]} for label in label_order]

    render(services, subtitle="на сегодня", out_path=OUT_PATH)
    send_document(OUT_PATH, caption="Свободные окошки на сегодня готовы. Можно публиковать в Stories.")
    print("rendered and sent:", services)
    return True


def main():
    now_msk = datetime.datetime.now(MSK)
    if not 9 <= now_msk.hour < 22:
        print("Вне времени работы студии (09:00–22:00 МСК) — пропускаю.")
        return

    q_state = load_json(Q_STATE_PATH, None)
    if not q_state or datetime.datetime.fromtimestamp(q_state["ts"], MSK).date() != now_msk.date():
        print("Вопрос сегодня ещё не отправлен (state/last_question.json) — пропускаю.")
        return
    since_ts = q_state["ts"]
    question_mid = q_state.get("message_id")

    coll_state = load_json(COLLECTED_PATH, None)
    if not coll_state or coll_state.get("for_ts") != since_ts:
        # новый день / новый вопрос — начинаем сбор с нуля
        coll_state = {"for_ts": since_ts, "sent": False, "data": {}, "last_change": None}

    off_state = load_json(OFFSET_PATH, {"offset": 0})
    offset = off_state["offset"]

    updates = get_updates(offset)
    max_update_id = offset - 1
    command_requested = False
    command_msg_id = None
    last_data_date = None  # дата последнего сообщения, изменившего список окошек (для «тишины»)

    for upd in updates:
        max_update_id = max(max_update_id, upd["update_id"])
        msg = upd.get("message")
        if not msg:
            continue
        if str(msg.get("chat", {}).get("id")) != str(CHAT_ID):
            continue
        if msg.get("date", 0) < since_ts:
            continue
        text = msg.get("text", "")
        if not text:
            continue

        if is_help(text):
            send_message(HELP_TEXT, reply_to_message_id=msg.get("message_id"))
            continue

        is_cmd, remainder = parse_command(text)
        if is_cmd:
            command_requested = True
            command_msg_id = msg.get("message_id")
            # "/окошки очисти всё и добавь Ксению 12:00" — сперва очищаем,
            # потом добавляем то, что в этом же сообщении
            if wants_clear(remainder):
                coll_state["data"] = {}
            # после команды в том же сообщении могут быть имена и время
            # ("/окошки Оля 12:00") — разбираем и их; можно и убрать ("/окошки убрать Галя")
            _apply_masters(coll_state["data"], parse_message(remainder))
            _apply_removals(coll_state["data"], parse_removals(remainder))
            continue

        cleared = wants_clear(text)
        matches = parse_message(text)
        removals = parse_removals(text)
        if cleared or matches or removals:
            if cleared:
                # "очисти всё и добавь только Ксению 12:00" — стираем список и
                # собираем заново; раз список переделали, пришлём свежую картинку
                coll_state["data"] = {}
                coll_state["sent"] = False
            # заносим мастеров (сообщение заменяет их прежние окошки; две Ирины
            # в одном сообщении сохраняются как две записи) и обрабатываем удаления
            _apply_masters(coll_state["data"], matches)
            _apply_removals(coll_state["data"], removals)
            last_data_date = max(last_data_date or 0, msg.get("date", 0))
        else:
            reply_to = msg.get("reply_to_message")
            if question_mid and reply_to and reply_to.get("message_id") == question_mid:
                send_message(NOT_UNDERSTOOD_TEXT, reply_to_message_id=msg.get("message_id"))

    save_json(OFFSET_PATH, {"offset": max_update_id + 1})

    if last_data_date is not None:
        coll_state["last_change"] = max(coll_state.get("last_change") or 0, last_data_date)

    now = time.time()
    if command_requested:
        # сразу подтверждаем приём — чтобы в группе не гадали, жив ли бот; картинку шлём следом
        send_message(WORKING_TEXT, reply_to_message_id=command_msg_id)
        if render_and_send(coll_state["data"]):
            coll_state["sent"] = True
    elif not coll_state["sent"] and coll_state["data"]:
        # картинку отправляем сами, когда после последних окошек прошла «тишина»
        # (вдруг кто-то ещё дописывает мастеров). 30-минутного таймера больше нет.
        last_change = coll_state.get("last_change") or 0
        if now - last_change >= SETTLE_AFTER_MIN * 60:
            if render_and_send(coll_state["data"]):
                coll_state["sent"] = True

    save_json(COLLECTED_PATH, coll_state)


if __name__ == "__main__":
    main()
