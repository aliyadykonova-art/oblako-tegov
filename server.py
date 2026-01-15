
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import json
import os
import re
import requests
import threading
import time

app = Flask(__name__)
CORS(app)

ADMIN_PASSWORD = "29092009"
DATA_FILE = "data.json"

# Глобальное хранилище
current_data = {
    "formUrl": "",
    "sheetUrl": "",
    "words": [],
    "csvDirect": ""
}
data_lock = threading.Lock()


def load_data():
    global current_data
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                current_data = json.load(f)
        except:
            pass
    return current_data


def save_data():
    with data_lock:
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(current_data, f, ensure_ascii=False, indent=2)


def parse_csv_line(line):
    result = []
    current = ""
    in_quotes = False
    for char in line:
        if char == '"':
            in_quotes = not in_quotes
        elif char == ',' and not in_quotes:
            result.append(current.strip().strip('"'))
            current = ""
        else:
            current += char
    result.append(current.strip().strip('"'))
    return result


def parse_csv(csv_text):
    lines = [l for l in csv_text.split('\n') if l.strip()]
    if len(lines) < 2:
        return []
    word_count = {}
    for line in lines[1:]:
        cols = parse_csv_line(line)
        if len(cols) >= 2:
            word = cols[1].strip()
            if word:
                word_count[word] = word_count.get(word, 0) + 1
    return [{"text": w, "count": c} for w, c in word_count.items()]


def fetch_google_sheet():
    """Загрузить данные из Google Sheets"""
    global current_data

    with data_lock:
        url = current_data.get("sheetUrl", "")

    if not url:
        return

    match = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', url)
    if not match:
        return

    sheet_id = match.group(1)
    gid_match = re.search(r'[#&?]gid=(\d+)', url)
    gid = gid_match.group(1) if gid_match else "0"

    csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&gid={gid}"

    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0',
        }
        response = requests.get(csv_url, headers=headers, timeout=10)

        if response.status_code == 200:
            text = response.text
            if not text.strip().startswith('<!'):
                words = parse_csv(text)
                if words:
                    with data_lock:
                        current_data['words'] = words
                    save_data()
                    print(f"[AUTO] Обновлено слов: {len(words)}")
    except Exception as e:
        print(f"[AUTO] Ошибка: {e}")


def background_updater():
    """Фоновый поток для обновления каждые 2 секунды"""
    while True:
        time.sleep(2)
        fetch_google_sheet()


# Запускаем фоновый поток
updater_thread = threading.Thread(target=background_updater, daemon=True)
updater_thread.start()


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


@app.route('/<path:filename>')
def static_files(filename):
    return send_from_directory('.', filename)


@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    if data.get('password') == ADMIN_PASSWORD:
        return jsonify({"success": True})
    return jsonify({"success": False}), 401


@app.route('/api/config', methods=['GET'])
def get_config():
    with data_lock:
        return jsonify(current_data)


@app.route('/api/config', methods=['POST'])
def save_config_endpoint():
    global current_data
    req = request.get_json() or {}

    if req.get('password') != ADMIN_PASSWORD:
        return jsonify({"error": "Неверный пароль"}), 401

    with data_lock:
        for key in ['formUrl', 'sheetUrl', 'words', 'csvDirect']:
            if key in req:
                current_data[key] = req[key]

    save_data()

    # Если обновили URL таблицы - сразу загружаем
    if 'sheetUrl' in req:
        fetch_google_sheet()

    return jsonify({"success": True})


@app.route('/api/fetch-sheet', methods=['POST'])
def fetch_sheet():
    global current_data
    req = request.get_json() or {}
    url = req.get('url', '')

    if not url:
        return jsonify({"error": "URL не указан"}), 400

    # Сохраняем URL
    with data_lock:
        current_data['sheetUrl'] = url
    save_data()

    # Загружаем данные
    fetch_google_sheet()

    with data_lock:
        words = current_data.get('words', [])

    if words:
        return jsonify({"success": True, "words": words, "count": len(words)})
    else:
        return jsonify({"error": "Не удалось загрузить данные"}), 400


if __name__ == '__main__':
    load_data()
    print("=" * 50)
    print("Сервер 'Облако настроения'")
    print("=" * 50)
    print(f"Автообновление: каждые 2 секунды")
    print(f"Пароль админа: {ADMIN_PASSWORD}")
    print("")
    print("http://localhost:5000")
    print("=" * 50)

    app.run(host='0.0.0.0', port=5000, debug=False)  # debug=False важно для threading




