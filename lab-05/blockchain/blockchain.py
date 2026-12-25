import hashlib
import time

from block import Block


class Blockchain:
    def __init__(self):
        self.chain = []
        self.current_transactions = []
        self.create_block(proof=1, previous_hash="0")

    def create_block(self, proof, previous_hash):
        block = Block(len(self.chain) + 1, previous_hash, time.time(),
                      self.current_transactions, proof)
        self.current_transactions = []
        self.chain.append(block)
        return block

    def get_previous_block(self):
        return self.chain[-1]

    @staticmethod
    def is_valid_proof(proof, previous_proof):
        value = str(proof**2 - previous_proof**2).encode()
        return hashlib.sha256(value).hexdigest().startswith("0000")

    def proof_of_work(self, previous_proof):
        proof = 1
        while not self.is_valid_proof(proof, previous_proof):
            proof += 1
        return proof

    def add_transaction(self, sender, receiver, amount):
        self.current_transactions.append(
            {"sender": sender, "receiver": receiver, "amount": amount})
        return self.get_previous_block().index + 1

    def is_chain_valid(self, chain):
        for i, block in enumerate(chain):
            # Phát hiện khối bị sửa dữ liệu
            if block.hash != block.calculate_hash():
                return False
            if i == 0:
                continue
            previous = chain[i - 1]
            if block.previous_hash != previous.hash:
                return False
            if not self.is_valid_proof(block.proof, previous.proof):
                return False
        return True
