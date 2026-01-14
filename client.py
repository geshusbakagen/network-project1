import socket
from shared.protocol import (
    unpack_offer,
    pack_request,
    pack_client_decision,
    unpack_payload,
    RESULT_NOT_OVER,
    RESULT_TIE,
    RESULT_LOSS,
    RESULT_WIN,
    PAYLOAD_STRUCT,
)
from game import card_str, hand_value

BROADCAST_PORT = 13122
CLIENT_TEAM_NAME = "Blackijecky-Client"


def recv_exact(sock: socket.socket, n: int) -> bytes:
    """Receive exactly n bytes from a TCP socket or raise if connection closes."""
    data = b''
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("Connection closed while reading data")
        data += chunk
    return data


def listen_for_offer(timeout: float = 10.0):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('', BROADCAST_PORT))
        s.settimeout(timeout)

        print("Client started, listening for offer requests...")

        while True:
            try:
                data, addr = s.recvfrom(1024)
            except socket.timeout:
                print("No offers received (timeout).")
                return None

            offer = unpack_offer(data)
            if offer:
                server_ip = addr[0]
                server_port = offer['port']
                server_name = offer['server_name']
                print(f"Received offer from {server_ip}, server name: {server_name}, TCP port: {server_port}")
                return server_ip, server_port, server_name
            else:
                print(f"Ignoring invalid offer from {addr}")


def recv_payload_blocking(sock: socket.socket):
    data = recv_exact(sock, PAYLOAD_STRUCT.size)
    payload = unpack_payload(data)
    if not payload:
        raise ValueError("Invalid payload from server.")
    return payload


def play_round_client(sock: socket.socket, round_index: int):
    player_cards = []
    dealer_cards = []

    # Initial 3 payloads
    for i in range(3):
        payload = recv_payload_blocking(sock)
        rank, suit = payload['rank'], payload['suit']
        card = card_str(rank, suit)

        if i < 2:
            player_cards.append((rank, suit))
            print(f"Player card {i+1}: {card}")
        else:
            dealer_cards.append((rank, suit))
            print(f"Dealer shows: {card}")

    # Player turn
    while True:
        player_total = hand_value(player_cards)
        print(f"Your total: {player_total}")

        while True:
            choice = input("Hit or Stand? [h/s]: ").strip().lower()
            if choice in ('h', 's'):
                break
            print("Invalid choice, please enter 'h' or 's'.")

        decision = "Hittt" if choice == 'h' else "Stand"
        sock.sendall(pack_client_decision(decision))

        if decision == "Hittt":
            payload = recv_payload_blocking(sock)
            rank, suit = payload['rank'], payload['suit']
            result = payload['result']

            player_cards.append((rank, suit))
            print(f"You drew: {card_str(rank, suit)}, new total: {hand_value(player_cards)}")

            if result != RESULT_NOT_OVER:
                return result
        else:
            print("You chose to stand. Dealer's turn...")
            break

    # Dealer turn
    final_result = RESULT_NOT_OVER
    while True:
        payload = recv_payload_blocking(sock)
        rank, suit = payload['rank'], payload['suit']
        result = payload['result']

        if rank != 0 or suit != 0:
            dealer_cards.append((rank, suit))
            print(f"Dealer draws: {card_str(rank, suit)}")

        if result != RESULT_NOT_OVER:
            final_result = result
            break

    print(f"Final totals - You: {hand_value(player_cards)}, Dealer: {hand_value(dealer_cards)}")

    if final_result == RESULT_WIN:
        print("You win!")
    elif final_result == RESULT_LOSS:
        print("You lose.")
    elif final_result == RESULT_TIE:
        print("It's a tie.")

    return final_result


def play_session(server_ip: str, server_port: int, num_rounds: int):
    wins = 0
    losses = 0
    ties = 0

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.connect((server_ip, server_port))
        except OSError as e:
            print(f"Failed to connect to server {server_ip}:{server_port} - {e}")
            return

        print(f"Connected to server {server_ip}:{server_port}")
        s.sendall(pack_request(num_rounds, CLIENT_TEAM_NAME))

        for round_index in range(1, num_rounds + 1):
            print(f"\n=== Round {round_index} ===")
            try:
                result = play_round_client(s, round_index)
            except (ConnectionError, ValueError) as e:
                print(f"Error during round {round_index}: {e}")
                break

            if result == RESULT_WIN:
                wins += 1
            elif result == RESULT_LOSS:
                losses += 1
            elif result == RESULT_TIE:
                ties += 1

    total_rounds = wins + losses + ties
    win_rate = (wins / total_rounds) if total_rounds > 0 else 0.0
    print(f"\nFinished playing {total_rounds} rounds, win rate: {win_rate:.2f}")
    print(f"Stats: {wins} wins, {losses} losses, {ties} ties.")


def main():
    while True:
        offer = listen_for_offer()
        if not offer:
            retry = input("No offers found. Retry? [y/n]: ").strip().lower()
            if retry != 'y':
                break
            continue

        server_ip, server_port, server_name = offer
        print(f"Connecting to '{server_name}' at {server_ip}:{server_port}...")

        while True:
            try:
                rounds_str = input("Enter number of rounds to play (1-255): ").strip()
                num_rounds = int(rounds_str)
                if 1 <= num_rounds <= 255:
                    break
            except ValueError:
                pass
            print("Invalid number, please enter an integer between 1 and 255.")

        play_session(server_ip, server_port, num_rounds)

        again = input("\nPlay again with another server? [y/n]: ").strip().lower()
        if again != 'y':
            break


if __name__ == "__main__":
    main()