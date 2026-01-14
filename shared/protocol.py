import struct

# Protocol constants
MAGIC_COOKIE = 0xabcddcba

MSG_TYPE_OFFER = 0x2
MSG_TYPE_REQUEST = 0x3
MSG_TYPE_PAYLOAD = 0x4

# Result codes (server -> client)
RESULT_NOT_OVER = 0x0
RESULT_TIE = 0x1
RESULT_LOSS = 0x2
RESULT_WIN = 0x3

# Fixed sizes
SERVER_NAME_SIZE = 32
CLIENT_NAME_SIZE = 32

# UDP offer format:
# Magic cookie (4 bytes), message type (1 byte), TCP port (2 bytes), server name (32 bytes)
OFFER_STRUCT = struct.Struct('!IbH32s')

# TCP request format:
# Magic cookie (4 bytes), message type (1 byte), number of rounds (1 byte), client name (32 bytes)
REQUEST_STRUCT = struct.Struct('!IbB32s')

# TCP payload format (both directions):
# Magic cookie (4 bytes), message type (1 byte),
# client decision (5 bytes, ASCII "Hittt" or "Stand"),
# server result (1 byte),
# card rank (2 bytes, 01-13),
# card suit (1 byte, 0-3 for H/D/C/S)
PAYLOAD_STRUCT = struct.Struct('!Ib5sBHB')


def _encode_name(name: str, size: int) -> bytes:
    """Encode a name into fixed-length bytes, padded with 0x00 or truncated."""
    raw = name.encode('utf-8')
    if len(raw) > size:
        return raw[:size]
    return raw.ljust(size, b'\x00')


def _decode_name(raw: bytes) -> str:
    """Decode a fixed-length name, stripping trailing null bytes."""
    return raw.rstrip(b'\x00').decode('utf-8', errors='ignore')


# -----------------------
# Offer (server -> client)
# -----------------------

def pack_offer(tcp_port: int, server_name: str) -> bytes:
    return OFFER_STRUCT.pack(
        MAGIC_COOKIE,
        MSG_TYPE_OFFER,
        tcp_port,
        _encode_name(server_name, SERVER_NAME_SIZE)
    )


def unpack_offer(data: bytes):
    if len(data) < OFFER_STRUCT.size:
        return None
    magic, msg_type, port, raw_name = OFFER_STRUCT.unpack(data[:OFFER_STRUCT.size])
    if magic != MAGIC_COOKIE or msg_type != MSG_TYPE_OFFER:
        return None
    return {
        'port': port,
        'server_name': _decode_name(raw_name),
    }


# ------------------------
# Request (client -> server)
# ------------------------

def pack_request(num_rounds: int, client_name: str) -> bytes:
    num_rounds = max(1, min(255, num_rounds))  # 1 byte
    return REQUEST_STRUCT.pack(
        MAGIC_COOKIE,
        MSG_TYPE_REQUEST,
        num_rounds,
        _encode_name(client_name, CLIENT_NAME_SIZE)
    )


def unpack_request(data: bytes):
    if len(data) < REQUEST_STRUCT.size:
        return None
    magic, msg_type, num_rounds, raw_name = REQUEST_STRUCT.unpack(data[:REQUEST_STRUCT.size])
    if magic != MAGIC_COOKIE or msg_type != MSG_TYPE_REQUEST:
        return None
    return {
        'num_rounds': num_rounds,
        'client_name': _decode_name(raw_name),
    }


# ------------------------
# Payload (both directions)
# ------------------------

def pack_client_decision(decision: str) -> bytes:
    """
    Client -> Server payload.
    decision: "Hittt" or "Stand" (exactly 5 chars).
    Result and card fields are set to zero.
    """
    decision = decision[:5].ljust(5, ' ')
    return PAYLOAD_STRUCT.pack(
        MAGIC_COOKIE,
        MSG_TYPE_PAYLOAD,
        decision.encode('ascii', errors='ignore'),
        RESULT_NOT_OVER,
        0,  # rank
        0   # suit
    )


def pack_server_payload(result: int, rank: int, suit: int) -> bytes:
    """
    Server -> Client payload.
    decision field is ignored by client; we fill with spaces.
    rank: 1-13, suit: 0-3 (H/D/C/S), or 0 if no card.
    """
    decision = b'     '
    return PAYLOAD_STRUCT.pack(
        MAGIC_COOKIE,
        MSG_TYPE_PAYLOAD,
        decision,
        result,
        rank,
        suit
    )


def unpack_payload(data: bytes):
    if len(data) < PAYLOAD_STRUCT.size:
        return None
    magic, msg_type, raw_decision, result, rank, suit = PAYLOAD_STRUCT.unpack(
        data[:PAYLOAD_STRUCT.size]
    )
    if magic != MAGIC_COOKIE or msg_type != MSG_TYPE_PAYLOAD:
        return None
    decision = raw_decision.decode('ascii', errors='ignore').strip()
    return {
        'decision': decision,
        'result': result,
        'rank': rank,
        'suit': suit,
    }