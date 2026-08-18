import random
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

TRUMPS = ["Spades", "Diamonds", "Clubs", "Hearts", "No Trump"]
SUITS = ["Spades", "Diamonds", "Clubs", "Hearts"]
VALUES = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
CARD_VALUES = {"2":2, "3":3, "4":4, "5":5, "6":6, "7":7, "8":8, "9":9, "10":10, "J":11, "Q":12, "K":13, "A":14}

game_state = {
    "players": [],         # List of {"id": pid, "name": name, "score": 0, "bid": "-", "tricks_won": 0}
    "round_number": 1,   
    "cards_to_deal": 13, 
    "trump_suit": "Spades",
    "hands": {},         
    "table": [],          
    "phase": "lobby",      
    "round_starter_idx": 0, 
    "current_turn_idx": 0,  
    "bids_collected": 0,    
    "error_message": ""    
}

def get_next_round_info(current_round):
    cards = 14 - current_round
    trump = TRUMPS[(current_round - 1) % 5]
    return cards, trump

def determine_trick_winner(table_cards, trump):
    if not table_cards:
        return None
    led_suit = table_cards[0]["card"]["suit"]
    best_card_idx = 0
    for i in range(1, len(table_cards)):
        current_card = table_cards[i]["card"]
        best_card = table_cards[best_card_idx]["card"]
        
        if trump != "No Trump" and current_card["suit"] == trump and best_card["suit"] != trump:
            best_card_idx = i
        elif trump != "No Trump" and current_card["suit"] == trump and best_card["suit"] == trump:
            if CARD_VALUES[current_card["value"]] > CARD_VALUES[best_card["value"]]:
                best_card_idx = i
        elif current_card["suit"] == led_suit and best_card["suit"] == led_suit:
            if CARD_VALUES[current_card["value"]] > CARD_VALUES[best_card["value"]]:
                best_card_idx = i
        elif current_card["suit"] == led_suit and best_card["suit"] != led_suit and best_card["suit"] != trump:
            best_card_idx = i
    return table_cards[best_card_idx]["player_id"]

def check_and_auto_score_round():
    """Automatically evaluates the round if all players have run out of cards."""
    # Ensure we are in play phase and everyone has 0 cards left in hand
    if game_state["phase"] == "playing":
        all_empty = True
        for p in game_state["players"]:
            if len(game_state["hands"].get(p["id"], [])) > 0:
                all_empty = False
                break
        
        # If all hands are spent and table is clear, run calculation loop instantly
        if all_empty and len(game_state["table"]) == 0:
            for p in game_state["players"]:
                if p["bid"] != "-" and int(p["bid"]) == p["tricks_won"]:
                    p["score"] += (10 + int(p["bid"]))
            
            if game_state["round_number"] < 12:
                game_state["round_number"] += 1
                # Trigger automatic shuffle and redeal for the next sequence round
                start_round_logic()

def start_round_logic():
    if len(game_state["players"]) < 4:
        return
    if game_state["round_number"] == 1:
        game_state["round_starter_idx"] = random.randint(0, 3)
    else:
        game_state["round_starter_idx"] = (game_state["round_starter_idx"] + 1) % 4

    game_state["current_turn_idx"] = game_state["round_starter_idx"]
    game_state["bids_collected"] = 0
    game_state["phase"] = "bidding"
    game_state["table"] = []
    game_state["error_message"] = ""

    cards, trump = get_next_round_info(game_state["round_number"])
    game_state["cards_to_deal"] = cards
    game_state["trump_suit"] = trump

    deck = [{"suit": s, "value": v} for s in SUITS for v in VALUES]
    random.shuffle(deck)

    for p in game_state["players"]:
        p["bid"] = "-"
        p["tricks_won"] = 0
        game_state["hands"][p["id"]] = [deck.pop() for _ in range(game_state["cards_to_deal"])]

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/state')
def get_state():
    current_turn_name = "Nobody"
    if len(game_state["players"]) > 0 and game_state["phase"] != "lobby":
        idx = game_state["current_turn_idx"]
        if idx < len(game_state["players"]):
            current_turn_name = game_state["players"][idx]["name"]

    return jsonify({
        "round": game_state["round_number"],
        "cards_to_deal": game_state["cards_to_deal"],
        "trump": game_state["trump_suit"],
        "players": game_state["players"],
        "hands": game_state["hands"],
        "table": game_state["table"],
        "phase": game_state["phase"],
        "current_turn_name": current_turn_name,
        "error_message": game_state["error_message"]
    })

@app.route('/api/join')
def join():
    pid = request.args.get('id')
    name = request.args.get('name')
    if not any(p['id'] == pid for p in game_state["players"]):
        if len(game_state["players"]) < 4:
            game_state["players"].append({
                "id": pid, "name": name, "score": 0, "bid": "-", "tricks_won": 0
            })
    return "OK"

@app.route('/api/remove_player')
def remove_player():
    """Removes a player completely from the current active game session layout room."""
    pid = request.args.get('id')
    # Filter player out of the main array matrix
    game_state["players"] = [p for p in game_state["players"] if p["id"] != pid]
    if pid in game_state["hands"]:
        del game_state["hands"][pid]
    # Re-verify and reset state to lobby if player count drops below 4
    if len(game_state["players"]) < 4:
        game_state["phase"] = "lobby"
    return "OK"

@app.route('/api/start_round')
def start_round():
    if len(game_state["players"]) < 4:
        return "NEED_4_PLAYERS"
    start_round_logic()
    return "OK"

@app.route('/api/bid')
def bid():
    pid = request.args.get('id')
    bid_val = int(request.args.get('bid', 0))
    game_state["error_message"] = ""

    active_player = game_state["players"][game_state["current_turn_idx"]]
    if active_player["id"] != pid:
        return "OUT_OF_TURN"

    if game_state["bids_collected"] == 3:
        current_total = sum(int(p["bid"]) for p in game_state["players"] if p["bid"] != "-")
        if current_total + bid_val == game_state["cards_to_deal"]:
            game_state["error_message"] = f"Invalid bid! Total bids cannot equal {game_state['cards_to_deal']}."
            return "INVALID_BID"

    active_player["bid"] = bid_val
    game_state["bids_collected"] += 1

    if game_state["bids_collected"] == 4:
        game_state["phase"] = "playing"
        game_state["current_turn_idx"] = game_state["round_starter_idx"] 
    else:
        game_state["current_turn_idx"] = (game_state["current_turn_idx"] + 1) % 4

    return "OK"
@app.route('/api/play_card')
def play_card():
    pid = request.args.get('id')
    idx = int(request.args.get('idx'))
    game_state["error_message"] = ""

    if game_state["phase"] != "playing":
        return "NOT_PLAYING_PHASE"

    # STRICT SAFETY LOCK: Block plays if the table has a completed trick waiting to be cleared
    if len(game_state["table"]) >= 4:
        game_state["error_message"] = "Table is full! Clear the completed trick before playing."
        return "TABLE_FULL"

    active_player = game_state["players"][game_state["current_turn_idx"]]
    if active_player["id"] != pid:
        return "OUT_OF_TURN"

    if pid in game_state["hands"] and 0 <= idx < len(game_state["hands"][pid]):
        player_hand = game_state["hands"][pid]
        chosen_card = player_hand[idx]

        # Enforce Rule: Must Follow Suit
        if len(game_state["table"]) > 0:
            led_suit = game_state["table"][0]["card"]["suit"]
            has_led_suit = any(card["suit"] == led_suit for card in player_hand)
            
            if has_led_suit and chosen_card["suit"] != led_suit:
                game_state["error_message"] = f"Illegal Move! You must follow suit and play a card from {led_suit}."
                return "MUST_FOLLOW_SUIT"

        card = player_hand.pop(idx)
        game_state["table"].append({
            "player_id": pid,
            "player": active_player["name"], 
            "card": card
        })

        if len(game_state["table"]) == 4:
            winner_id = determine_trick_winner(game_state["table"], game_state["trump_suit"])
            for idx_p, p in enumerate(game_state["players"]):
                if p["id"] == winner_id:
                    p["tricks_won"] += 1
                    # Rule: Trick winner leads next card
                    game_state["current_turn_idx"] = idx_p
                    break
        else:
            game_state["current_turn_idx"] = (game_state["current_turn_idx"] + 1) % 4

    return "OK"


@app.route('/api/clear_table')
def clear_table():
    if len(game_state["table"]) == 4:
        game_state["table"] = []
        # Check if this clear completes the entire card round
        check_and_auto_score_round()
    return "OK"

@app.route('/api/reset')
def reset():
    global game_state
    game_state = {
        "players": [], "round_number": 1, "cards_to_deal": 13,
        "trump_suit": "Spades", "hands": {}, "table": [], "phase": "lobby",
        "round_starter_idx": 0, "current_turn_idx": 0, "bids_collected": 0, "error_message": ""
    }
    return "OK"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
