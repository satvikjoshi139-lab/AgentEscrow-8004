CREATE TABLE bounties (
	request_hash VARCHAR(66) NOT NULL, 
	requester VARCHAR(42) NOT NULL, 
	agent VARCHAR(42) NOT NULL, 
	reward_wei VARCHAR(78) NOT NULL, 
	deadline INTEGER NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	prompt TEXT, 
	output_hash VARCHAR(66), 
	score INTEGER, 
	tx_hash VARCHAR(66), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (request_hash)
);

CREATE TABLE cursor_state (
	id VARCHAR(64) NOT NULL, 
	last_block INTEGER NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
