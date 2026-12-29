from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

# Хранилище данных в оперативной памяти
players = {}
game_state = {
    "status": "active",  # active или paused
    "announcement": "Добро пожаловать на урок информатики!"
}

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/admin')
def admin():
    return render_template('admin.html')

# API для игроков
@app.route('/api/join', methods=['POST'])
def join():
    name = request.json.get('name', '').strip()
    if not name:
        return jsonify({"error": "Введите имя"}), 400
    if name not in players:
        players[name] = {"score": 0, "banned": False}
    return jsonify({"status": "ok", "player": players[name]})

@app.route('/api/click', methods=['POST'])
def click():
    name = request.json.get('name')
    if name not in players:
        return jsonify({"error": "Игрок не найден"}), 404
    if players[name]["banned"]:
        return jsonify({"error": "Вы заблокированы учителем"}), 403
    if game_state["status"] != "active":
        return jsonify({"error": "Игра на паузе"}), 403
    
    players[name]["score"] += 1
    return jsonify({"score": players[name]["score"]})

@app.route('/api/state', methods=['GET'])
def get_state():
    # Сортируем лидеров по убыванию очков
    leaderboard = sorted(
        [{"name": k, "score": v["score"], "banned": v["banned"]} for k, v in players.items()],
        key=lambda x: x["score"],
        reverse=True
    )
    return jsonify({
        "leaderboard": leaderboard,
        "game_state": game_state
    })

# API для админ-панели
@app.route('/api/admin/action', methods=['POST'])
def admin_action():
    data = request.json
    action = data.get('action')
    target = data.get('target')

    if action == 'toggle_pause':
        game_state["status"] = "paused" if game_state["status"] == "active" else "active"
    elif action == 'reset_all':
        for p in players:
            players[p]["score"] = 0
    elif action == 'clear_players':
        players.clear()
    elif action == 'ban' and target in players:
        players[target]["banned"] = not players[target]["banned"]
    elif action == 'kick' and target in players:
        del players[target]
    elif action == 'announce':
        game_state["announcement"] = data.get('text', '')

    return jsonify({"status": "ok"})

if __name__ == '__main__':
    # host='0.0.0.0' открывает доступ для всех устройств в локальной сети
    app.run(host='0.0.0.0', port=5000)