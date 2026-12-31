"""Records that people sign with their own wallet (MetaMask), on the same Besu network as the automatic ones.

contracts     deploys the smart contracts, finds them again and calls them
wallets       proves who controls a wallet, and gives approved wallets their roles in the smart contract
records       what can be registered: evidence, custody events, incidents, threat reports
transactions  prepares a transaction, and confirms it from its receipt. A browser can never confirm anything
worker        the background thread that keeps all of this in step with the blockchain
"""
