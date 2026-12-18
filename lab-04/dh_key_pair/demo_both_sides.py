"""Demo bổ sung: chứng minh Alice và Bob ra CÙNG shared secret."""
from cryptography.hazmat.primitives.asymmetric import dh

parameters = dh.generate_parameters(generator=2, key_size=2048)
alice_priv = parameters.generate_private_key()
bob_priv = parameters.generate_private_key()

alice_secret = alice_priv.exchange(bob_priv.public_key())
bob_secret = bob_priv.exchange(alice_priv.public_key())

print("Alice:", alice_secret.hex()[:64], "...")
print("Bob  :", bob_secret.hex()[:64], "...")
print("Giống nhau:", alice_secret == bob_secret)
