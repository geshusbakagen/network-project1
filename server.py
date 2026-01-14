import socket
import threading
import time

from shared.protocol import (
    pack_offer,
    unpack_request,
    pack_server_payload,
    unpack_payload,
    RESULT_NOT_OVER,
    RESULT_TIE,
    RESULT_LOSS,
    RESULT_WIN,
    REQUEST_STRUCT,
    PAYLOAD_STRUCT,
)
from game import create_shuffled_deck, hand_value, card_str

BROADCAST_PORT = 13122
SERVER_NAME = "Blackijecky-Server"


def recv_exact(sock: socket.socket, n: int) -> bytes:
    """Receive exactly n bytes from a TCP socket or raise if connection closes."""
    data = b''
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("Connection closed while reading data")
        data += chunk
    return data


def broadcast_offers(tcp_port: int, stop_event: threading.Event):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        offer_msg = pack_offer(tcp_port, SERVER_NAME)
        while not stop_event.is_set():
            try:
                s.sendto(offer_msg, ('<broadcast>', BROADCAST_PORT))
            except OSError:
                pass
            time.sleep(1.0)


def handle_client(conn: socket.socket, addr):
    print(f"[+] New connection from {addr}")
    try:
        # Receive fixed-size request
        data = recv_exact(conn, REQUEST_STRUCT.size)
        req = unpack_request(data)
        if not req:
            print(f"[!] Invalid request from {addr}, closing.")
            return
        num_rounds = req['num_rounds']
        client_name = req['client_name']
        print(f"[+] Client '{client_name}' requested {num_rounds} rounds.")

        for round_index in range(1, num_rounds + 1):
            print(f"\n[Round {round_index}] Starting round for {client_name} ({addr})")
            play_round(conn, client_name, round_index)

    except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, ConnectionError) as e:
        print(f"[!] Connection error with {addr}: {e}")
    finally:
        conn.close()
        print(f"[-] Connection closed with {addr}")


def recv_payload(conn: socket.socket):
    data = recv_exact(conn, PAYLOAD_STRUCT.size)
    payload = unpack_payload(data)
    if not payload:
        raise ValueError("Invalid payload from client")
    return payload


def play_round(conn: socket.socket, client_name: str, round_index: int):
    deck = create_shuffled_deck()

    # Initial deal
    player_cards = [deck.pop(), deck.pop()]
    dealer_cards = [deck.pop(), deck.pop()]  # dealer_cards[1] is hidden

    # Send player cards
    for rank, suit in player_cards:
        conn.sendall(pack_server_payload(RESULT_NOT_OVER, rank, suit))
        print(f"[Round {round_index}] Dealt to player {client_name}: {card_str(rank, suit)}")

    # Send dealer visible card
    visible_rank, visible_suit = dealer_cards[0]
    conn.sendall(pack_server_payload(RESULT_NOT_OVER, visible_rank, visible_suit))
    print(f"[Round {round_index}] Dealer shows: {card_str(visible_rank, visible_suit)}")

    # Player turn
    while True:
        try:
            payload = recv_payload(conn)
        except (ConnectionError, ValueError) as e:
            print(f"[Round {round_index}] Error receiving decision from {client_name}: {e}")
            return

        decision = payload['decision']
        if decision == "Hittt":
            rank, suit = deck.pop()
            player_cards.append((rank, suit))
            total = hand_value(player_cards)
            print(f"[Round {round_index}] Player {client_name} hits: {card_str(rank, suit)} (total={total})")

            if total > 21:
                conn.sendall(pack_server_payload(RESULT_LOSS, rank, suit))
                print(f"[Round {round_index}] Player {client_name} busts with {total}. Dealer wins.")
                return
            else:
                conn.sendall(pack_server_payload(RESULT_NOT_OVER, rank, suit))

        elif decision == "Stand":
            print(f"[Round {round_index}] Player {client_name} stands.")
            break
        else:
            print(f"[Round {round_index}] Unknown decision '{decision}' from {client_name}, ignoring.")

    # Dealer turn
    print(f"[Round {round_index}] Dealer reveals hidden card.")
    hidden_rank, hidden_suit = dealer_cards[1]
    conn.sendall(pack_server_payload(RESULT_NOT_OVER, hidden_rank, hidden_suit))
    print(f"[Round {round_index}] Dealer hidden card: {card_str(hidden_rank, hidden_suit)}")

    while True:
        dealer_total = hand_value(dealer_cards)
        print(f"[Round {round_index}] Dealer total: {dealer_total}")
        if dealer_total < 17:
            rank, suit = deck.pop()
            dealer_cards.append((rank, suit))
            dealer_total = hand_value(dealer_cards)
            print(f"[Round {round_index}] Dealer hits: {card_str(rank, suit)} (total={dealer_total})")

            if dealer_total > 21:
                conn.sendall(pack_server_payload(RESULT_WIN, rank, suit))
                print(f"[Round {round_index}] Dealer busts with {dealer_total}. Player {client_name} wins.")
                return
            else:
                conn.sendall(pack_server_payload(RESULT_NOT_OVER, rank, suit))
        else:
            print(f"[Round {round_index}] Dealer stands with {dealer_total}.")
            break

    # Compare totals
    player_total = hand_value(player_cards)
    dealer_total = hand_value(dealer_cards)
    print(f"[Round {round_index}] Final totals - Player: {player_total}, Dealer: {dealer_total}")

    if player_total > dealer_total:
        result = RESULT_WIN
        print(f"[Round {round_index}] Player {client_name} wins.")
    elif dealer_total > player_total:
        result = RESULT_LOSS
        print(f"[Round {round_index}] Dealer wins.")
    else:
        result = RESULT_TIE
        print(f"[Round {round_index}] It's a tie.")

    conn.sendall(pack_server_payload(result, 0, 0))


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_sock:
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind(('', 0))
        server_sock.listen()
        tcp_port = server_sock.getsockname()[1]
        server_ip = socket.gethostbyname(socket.gethostname())
        print(f"Server started, listening on IP address {server_ip}, TCP port {tcp_port}")

        stop_event = threading.Event()
        broadcaster = threading.Thread(target=broadcast_offers, args=(tcp_port, stop_event), daemon=True)
        broadcaster.start()

        try:
            while True:
                conn, addr = server_sock.accept()
                t = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
                t.start()
        except KeyboardInterrupt:
            print("\nShutting down server...")
        finally:
            stop_event.set()
            time.sleep(0.5)


if __name__ == "__main__":
    main()