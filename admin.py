from flask import Blueprint, request, jsonify
from database import db
from models import Player, GameTime
from game_time import GameTime

admin = Blueprint('admin', __name__)

@admin.route('/pause', methods=['POST'])
def pause_game():
    game_time = GameTime.query.first()
    game_time.pause()
    return jsonify({"status": "paused"})

@admin.route('/resume', methods=['POST'])
def resume_game():
    game_time = GameTime.query.first()
    game_time.resume()
    return jsonify({"status": "resumed"})

@admin.route('/time', methods=['GET'])
def get_time():
    game_time = GameTime.query.first()
    return jsonify({"time": game_time.world.time, "paused": game_time.is_paused})