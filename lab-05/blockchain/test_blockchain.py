from blockchain import Blockchain

bc = Blockchain()
bc.add_transaction("Alice", "Bob", 10)
bc.add_transaction("Bob", "Charlie", 5)
bc.add_transaction("Charlie", "Alice", 3)

previous = bc.get_previous_block()
proof = bc.proof_of_work(previous.proof)
bc.add_transaction("Genesis", "Miner", 1)
bc.create_block(proof, previous.hash)

for block in bc.chain:
    print(f"Block #{block.index}")
    print("Timestamp:", block.timestamp)
    print("Transactions:", block.transactions)
    print("Proof:", block.proof)
    print("Previous Hash:", block.previous_hash)
    print("Hash:", block.hash)
    print("-" * 34)

print("Is Blockchain Valid:", bc.is_chain_valid(bc.chain))

# Thử sửa dữ liệu
bc.chain[1].transactions[0]["amount"] = 1000
print("Sau khi sửa giao dịch:", bc.is_chain_valid(bc.chain))
