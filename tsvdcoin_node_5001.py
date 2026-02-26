import datetime
import hashlib
import json
import sys
from flask import Flask, jsonify, request
import requests
from uuid import uuid4
from urllib.parse import urlparse

class Blockchain:
    def __init__(self, node_address=None):
        self.chain = []
        self.pending_transactions = []
        self.nodes = set()
        self.mining_reward = 100
        self.difficulty = 4
        #self.block_time_target = 10
        if node_address:
            self.pending_transactions.append({
                'sender': '0',
                'receiver': node_address,
                'amount': self.mining_reward,
                'timestamp': str(datetime.datetime.now())
            })
        self.create_block(proof=1, previous_hash='0', block_hash='0', merkle_root='0')

    def create_block(self, proof, previous_hash, block_hash, merkle_root=None, timestamp=None):
        if timestamp is None:
            timestamp = str(datetime.datetime.now())
        if merkle_root is None:
            merkle_root = self.create_merkle_root(self.pending_transactions)

        block = {
            'index': len(self.chain) + 1,
            'timestamp': timestamp,
            'proof': proof,
            'previous_hash': previous_hash,
            'transactions': self.pending_transactions.copy(),
            'merkle_root': merkle_root
        }

        #block['block_hash'] = self.hash(block)
        block['block_hash'] = block_hash
        self.pending_transactions = []
        self.chain.append(block)
        return block

    def get_previous_block(self):
        return self.chain[-1]

    def proof_of_work(self, previous_hash, merkle_root, timestamp):
        nonce = 0
        while True:
            data = str(previous_hash) + str(merkle_root) + str(timestamp) + str(nonce)
            hash_operation = hashlib.sha256(data.encode()).hexdigest()

            if hash_operation[:self.difficulty] == '0' * self.difficulty:
                return nonce, hash_operation
            nonce += 1

    # def adjust_difficulty(self):
    #     if len(self.chain) < 2:
    #         return self.difficulty

    #     last_block = self.chain[-1]
    #     previous_block = self.chain[-2]

    #     last_time = datetime.datetime.strptime(last_block['timestamp'], '%Y-%m-%d %H:%M:%S.%f')
    #     prev_time = datetime.datetime.strptime(previous_block['timestamp'], '%Y-%m-%d %H:%M:%S.%f')

    #     time_diff = (last_time - prev_time).total_seconds()

    #     if time_diff < self.block_time_target / 2:
    #         self.difficulty += 1
    #     elif time_diff > self.block_time_target * 2:
    #         self.difficulty = max(1, self.difficulty - 1)

    #     return self.difficulty

    # def hash(self, block):
    #     block_copy = block.copy()
    #     # Remove the block_hash key if it exists to ensure consistent hashing
    #     if 'block_hash' in block_copy:
    #         del block_copy['block_hash']
    #     encoded_block = json.dumps(block_copy, sort_keys=True).encode()
    #     return hashlib.sha256(encoded_block).hexdigest()

    def is_chain_valid(self, chain):
        if not chain:
            return False

        previous_block = chain[0]
        block_index = 1

        if previous_block['index'] != 1 or previous_block['previous_hash'] != '0':
            return False

        while block_index < len(chain):
            block = chain[block_index]

            # 1. Verify previous hash link
            if block['previous_hash'] != previous_block['block_hash']:
                return False

            # 2. Verify Merkle Root
            calculated_merkle_root = self.create_merkle_root(block['transactions'])
            if block['merkle_root'] != calculated_merkle_root:
                return False

            # 3. Verify Proof of Work and Difficulty
            previous_hash = block['previous_hash']
            merkle_root = block['merkle_root']
            timestamp = block['timestamp']
            nonce = block['proof']
            data = str(previous_hash) + str(merkle_root) + str(timestamp) + str(nonce)
            block_hash = hashlib.sha256(data.encode()).hexdigest()

            if block_hash[:self.difficulty] != '0' * self.difficulty:
                return False

            # 4. Verify stored hash matches calculated hash
            if 'block_hash' in block and block['block_hash'] != block_hash:
                return False

            previous_block = block
            block_index += 1

        return True

    def add_transaction(self, sender, receiver, amount):
        if not sender or not receiver:
            return "Sender and receiver cannot be empty"
        if not isinstance(amount, (int, float)):
            return "Amount must be a number"
        if amount <= 0:
            return "Amount must be positive"
        if sender == receiver:
            return "Cannot send coins to yourself"

        if sender != "0":
            balance = self.get_balance(sender)
            if balance < amount:
                return f"Insufficient balance. You have {balance}, need {amount}"

        transaction = {
            'sender': sender,
            'receiver': receiver,
            'amount': amount,
            'timestamp': str(datetime.datetime.now())
        }

        self.pending_transactions.append(transaction)
        previous_block = self.get_previous_block()
        return previous_block['index'] + 1

    def create_merkle_root(self, transactions):
        if not transactions:
            return '0'

        transaction_hashes = [
            hashlib.sha256(json.dumps(tx, sort_keys=True).encode()).hexdigest()
            for tx in transactions
        ]

        while len(transaction_hashes) > 1:
            new_hashes = []
            for i in range(0, len(transaction_hashes), 2):
                hash1 = transaction_hashes[i]
                hash2 = transaction_hashes[i+1] if i+1 < len(transaction_hashes) else hash1
                combined_hash = hashlib.sha256((hash1 + hash2).encode()).hexdigest()
                new_hashes.append(combined_hash)
            transaction_hashes = new_hashes

        return transaction_hashes[0]

    def add_node(self, address):
        parsed_url = urlparse(address)
        self.nodes.add(parsed_url.netloc)

    def replace_chain(self):
        network = self.nodes
        longest_chain = None
        max_length = len(self.chain)

        for node in network:
            try:
                response = requests.get(f'http://{node}/get_chain', timeout=3)
                if response.status_code == 200:
                    length = response.json()['length']
                    chain = response.json()['chain']

                    if length > max_length and self.is_chain_valid(chain):
                        max_length = length
                        longest_chain = chain
            except requests.exceptions.RequestException:
                continue

        if longest_chain:
            old_pending = self.pending_transactions.copy()
            self.chain = longest_chain
            self.pending_transactions = []

            for tx in old_pending:
                if not self.is_transaction_in_chain(tx):
                    self.pending_transactions.append(tx)
            return True
        return False

    def is_transaction_in_chain(self, transaction):
        for block in self.chain:
            for tx in block['transactions']:
                if (tx['sender'] == transaction['sender'] and
                    tx['receiver'] == transaction['receiver'] and
                    tx['amount'] == transaction['amount'] and
                    tx.get('timestamp') == transaction.get('timestamp')):
                    return True
        return False

    def get_balance(self, address):
        balance = 0
        for block in self.chain:
            for transaction in block['transactions']:
                if transaction['receiver'] == address:
                    balance += transaction['amount']
                if transaction['sender'] == address:
                    balance -= transaction['amount']
        
        # also account for pending transactions to avoid double spending
        for transaction in self.pending_transactions:
            if transaction['sender'] == address:
                balance -= transaction['amount']
        return balance

app = Flask(__name__)

node_address = str(uuid4()).replace('-', '')
blockchain = Blockchain(node_address=node_address)

@app.route('/mine_block', methods=['GET'])
def mine_block():
    previous_block = blockchain.get_previous_block()
    previous_hash = previous_block['block_hash']

    blockchain.add_transaction(
        sender="0",
        receiver=node_address,
        amount=blockchain.mining_reward
    )

    merkle_root = blockchain.create_merkle_root(blockchain.pending_transactions)
    current_timestamp = str(datetime.datetime.now())

    nonce, block_hash = blockchain.proof_of_work(previous_hash, merkle_root, current_timestamp)

    block = blockchain.create_block(
        proof=nonce,
        previous_hash=previous_hash,
        block_hash=block_hash,
        merkle_root=merkle_root,
        timestamp=current_timestamp
    )

    #updates the difficulty after mining the block
    #blockchain.adjust_difficulty()

    response = {
        'message': 'Block mined successfully',
        'block': {
            'index': block['index'],
            'timestamp': block['timestamp'],
            'proof': block['proof'],
            'previous_hash': block['previous_hash'],
            'merkle_root': block['merkle_root'],
            'block_hash': block['block_hash'],
            'difficulty': blockchain.difficulty,
            'transaction_count': len(block['transactions'])
        }
    }
    return jsonify(response), 200

@app.route('/get_chain', methods=['GET'])
def get_chain():
    response = {
        'chain': blockchain.chain,
        'length': len(blockchain.chain),
        'pending_transactions': blockchain.pending_transactions,
        'difficulty': blockchain.difficulty
    }
    return jsonify(response), 200

@app.route('/is_valid', methods=['GET'])
def is_valid():
    valid = blockchain.is_chain_valid(blockchain.chain)
    response = {
        'message': 'Blockchain is valid' if valid else 'Blockchain is invalid',
        'valid': valid
    }
    return jsonify(response), 200

@app.route('/add_transaction', methods=['POST'])
def add_transaction():
    json_data = request.get_json()

    if not json_data:
        return jsonify({'message': 'No data provided'}), 400

    def process_transaction(tx_data):
        required_keys = ['sender', 'receiver', 'amount']
        if not all(key in tx_data for key in required_keys):
            return None, "Missing required fields"

        result = blockchain.add_transaction(
            tx_data['sender'],
            tx_data['receiver'],
            tx_data['amount']
        )

        if isinstance(result, str):
            return None, result
        return result, None

    if isinstance(json_data, list):
        results = []
        for tx in json_data:
            index, error = process_transaction(tx)
            if error:
                results.append({'status': 'failed', 'error': error})
            else:
                results.append({'status': 'added', 'block_index': index})

        return jsonify({
            'message': f'Processed {len(results)} transactions',
            'results': results
        }), 201

    elif isinstance(json_data, dict):
        index, error = process_transaction(json_data)
        if error:
            return jsonify({'message': error}), 400

        return jsonify({
            'message': f'Transaction will be added to Block {index}',
            'block_index': index
        }), 201

    else:
        return jsonify({'message': 'Invalid JSON format'}), 400

@app.route('/connect_node', methods=['POST'])
def connect_node():
    json_data = request.get_json()

    if not json_data or 'nodes' not in json_data:
        return jsonify({'message': 'No nodes provided'}), 400

    nodes = json_data.get('nodes')

    if not isinstance(nodes, list):
        nodes = [nodes]

    for node in nodes:
        blockchain.add_node(node)

    blockchain.replace_chain()

    response = {
        'message': 'Nodes connected successfully',
        'total_nodes': list(blockchain.nodes),
        'chain_synchronized': True
    }
    return jsonify(response), 201

@app.route('/replace_chain', methods=['GET'])
def replace_chain():
    is_chain_replaced = blockchain.replace_chain()

    if is_chain_replaced:
        response = {
            'message': 'Chain was replaced by the longest valid chain',
            'chain_length': len(blockchain.chain)
        }
    else:
        response = {
            'message': 'Current chain is already the longest valid chain',
            'chain_length': len(blockchain.chain)
        }
    return jsonify(response), 200

@app.route('/get_balance/<address>', methods=['GET'])
def get_balance(address):
    balance = blockchain.get_balance(address)
    return jsonify({
        'address': address,
        'balance': balance
    }), 200

@app.route('/get_pending_transactions', methods=['GET'])
def get_pending_transactions():
    return jsonify({
        'pending_transactions': blockchain.pending_transactions,
        'count': len(blockchain.pending_transactions)
    }), 200

if __name__ == '__main__':
    port = 5001
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            port = 5000

    print(f"Starting blockchain node on port {port}")
    print(f"Node address: {node_address}")
    print(f"Difficulty: {blockchain.difficulty}")

    app.run(host='0.0.0.0', port=port, debug=False)