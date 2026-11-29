"""Matérialise une attaque en vrai bytecode : ajoute du code inatteignable à la fin."""
from pyevmasm import assemble_one

# Opcodes fusionnés dans le dataset : on émet la variante la plus courte
_FORME = {"PUSH": "PUSH1 0x0", "DUP": "DUP1", "SWAP": "SWAP1", "LOG": "LOG0"}


def _octets(op: str) -> bytes:
    return assemble_one(_FORME.get(op, op)).bytes


def append_dead_code(bytecode: str, ajouts: dict) -> str:
    """Ajoute après le bytecode un STOP puis, pour chaque opcode, le nombre
    d'instructions demandé. Rien après le code d'origine n'est jamais exécuté :
    aucun saut existant ne pointe vers cette zone."""
    code = bytes.fromhex(bytecode.removeprefix("0x"))
    mort = b"\x00" + b"".join(_octets(op) * int(n) for op, n in ajouts.items() if n > 0)
    return "0x" + (code + mort).hex()