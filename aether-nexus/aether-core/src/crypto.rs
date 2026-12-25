//! HORS-Merkle Post-Quantum Signature Scheme
//!
//! Implementation of the HORS (Hash to Obtain Random Subset) signature scheme
//! combined with a Merkle tree for public key compression.
//!
//! Security: Post-quantum secure (based only on hash functions, no number theory)
//! Based on: Memory 29 — Quantum Cryptographic Guarantor Ω-1.0
//! Hash: SHA3-256

use sha3::{Sha3_256, Digest};
use rand::RngCore;
use serde::{Serialize, Deserialize};

/// HORS-Merkle signature parameters
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct HorsMerkleParams {
    /// Parameter t: log2 of number of secret keys (2^t keys)
    pub t: u8,
    /// Parameter k: number of indices derived from message hash
    pub k: usize,
}

impl Default for HorsMerkleParams {
    fn default() -> Self {
        // Conservative defaults: t=10 (1024 keys), k=32 indices
        Self { t: 10, k: 32 }
    }
}

impl HorsMerkleParams {
    /// Number of secret keys (2^t)
    pub fn n_keys(&self) -> usize {
        1usize << self.t
    }

    /// Validate parameters
    pub fn validate(&self) -> Result<(), CryptoError> {
        if self.t == 0 || self.t > 20 {
            return Err(CryptoError::InvalidParams("t must be in 1..=20".into()));
        }
        if self.k == 0 || self.k > 64 {
            return Err(CryptoError::InvalidParams("k must be in 1..=64".into()));
        }
        Ok(())
    }
}

/// HORS-Merkle secret key
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct HorsMerkleSecretKey {
    pub params: HorsMerkleParams,
    pub sks: Vec<[u8; 32]>,
    pub merkle_tree: MerkleTree,
}

/// HORS-Merkle public key (just the Merkle root)
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct HorsMerklePublicKey {
    pub params: HorsMerkleParams,
    pub root: [u8; 32],
}

/// HORS-Merkle signature
#[derive(Clone, Debug, Serialize, Deserialize, Default, PartialEq, Eq)]
pub struct HorsMerkleSignature {
    pub indices: Vec<usize>,
    pub values: Vec<[u8; 32]>,
    pub proofs: Vec<Vec<[u8; 32]>>,
}

/// Merkle tree for public key authentication
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct MerkleTree {
    pub leaves: Vec<[u8; 32]>,
    pub levels: Vec<Vec<[u8; 32]>>,
    pub root: [u8; 32],
}

impl MerkleTree {
    /// Build Merkle tree from leaves
    pub fn new(leaves: Vec<[u8; 32]>) -> Self {
        let mut levels = vec![leaves.clone()];
        let mut current = leaves;

        while current.len() > 1 {
            let mut next = Vec::new();
            for i in (0..current.len()).step_by(2) {
                let left = current[i];
                let right = if i + 1 < current.len() {
                    current[i + 1]
                } else {
                    left // duplicate last if odd
                };
                let mut hasher = Sha3_256::new();
                hasher.update(left);
                hasher.update(right);
                next.push(hasher.finalize().into());
            }
            levels.push(next.clone());
            current = next;
        }

        let root = current[0];
        Self { leaves: levels[0].clone(), levels, root }
    }

    /// Generate Merkle proof for leaf at index
    pub fn proof(&self, index: usize) -> Vec<[u8; 32]> {
        let mut proof = Vec::new();
        let mut idx = index;

        for level in &self.levels {
            if level.len() <= 1 {
                break;
            }
            let sibling = if idx % 2 == 0 {
                if idx + 1 < level.len() { level[idx + 1] } else { level[idx] }
            } else {
                level[idx - 1]
            };
            proof.push(sibling);
            idx /= 2;
        }

        proof
    }

    /// Verify Merkle proof
    pub fn verify_proof(root: [u8; 32], leaf: [u8; 32], index: usize, proof: &[[u8; 32]]) -> bool {
        let mut current = leaf;
        let mut idx = index;

        for sibling in proof {
            let mut hasher = Sha3_256::new();
            if idx % 2 == 0 {
                hasher.update(current);
                hasher.update(sibling);
            } else {
                hasher.update(sibling);
                hasher.update(current);
            }
            current = hasher.finalize().into();
            idx /= 2;
        }

        current == root
    }
}

/// Generate HORS-Merkle keypair
pub fn generate_keypair(params: &HorsMerkleParams) -> Result<(HorsMerkleSecretKey, HorsMerklePublicKey), CryptoError> {
    params.validate()?;
    let n = params.n_keys();
    let mut sks = Vec::with_capacity(n);
    let mut leaves = Vec::with_capacity(n);
    let mut rng = rand::thread_rng();

    for _ in 0..n {
        let mut sk = [0u8; 32];
        rng.fill_bytes(&mut sk);
        let mut hasher = Sha3_256::new();
        hasher.update(sk);
        let leaf: [u8; 32] = hasher.finalize().into();
        sks.push(sk);
        leaves.push(leaf);
    }

    let tree = MerkleTree::new(leaves);
    let pk = HorsMerklePublicKey {
        params: params.clone(),
        root: tree.root,
    };
    let sk = HorsMerkleSecretKey {
        params: params.clone(),
        sks,
        merkle_tree: tree,
    };

    Ok((sk, pk))
}

/// Sign message with HORS-Merkle
pub fn sign(sk: &HorsMerkleSecretKey, message: &[u8]) -> Result<HorsMerkleSignature, CryptoError> {
    let params = &sk.params;
    let n = params.n_keys();
    let k = params.k;

    // Derive k indices from message hash
    let mut hasher = Sha3_256::new();
    hasher.update(message);
    let hash: [u8; 32] = hasher.finalize().into();

    let mut indices = Vec::with_capacity(k);
    let mut values = Vec::with_capacity(k);
    let mut proofs = Vec::with_capacity(k);

    for i in 0..k {
        let start = (i * 4) % 32;
        let end = start + 4;
        let chunk = &hash[start..end.min(32)];
        let mut idx_bytes = [0u8; 4];
        idx_bytes[..chunk.len()].copy_from_slice(chunk);
        let idx = u32::from_be_bytes(idx_bytes) as usize % n;
        indices.push(idx);
        values.push(sk.sks[idx]);
        proofs.push(sk.merkle_tree.proof(idx));
    }

    Ok(HorsMerkleSignature { indices, values, proofs })
}

/// Verify HORS-Merkle signature
pub fn verify(pk: &HorsMerklePublicKey, message: &[u8], signature: &HorsMerkleSignature) -> Result<bool, CryptoError> {
    let params = &pk.params;
    let n = params.n_keys();
    let k = params.k;

    if signature.indices.len() != k || signature.values.len() != k || signature.proofs.len() != k {
        return Ok(false);
    }

    // Re-derive indices
    let mut hasher = Sha3_256::new();
    hasher.update(message);
    let hash: [u8; 32] = hasher.finalize().into();

    for i in 0..k {
        let start = (i * 4) % 32;
        let end = start + 4;
        let chunk = &hash[start..end.min(32)];
        let mut idx_bytes = [0u8; 4];
        idx_bytes[..chunk.len()].copy_from_slice(chunk);
        let expected_idx = u32::from_be_bytes(idx_bytes) as usize % n;

        if signature.indices[i] != expected_idx {
            return Ok(false);
        }

        // Verify leaf hash matches secret key
        let mut hasher = Sha3_256::new();
        hasher.update(signature.values[i]);
        let leaf: [u8; 32] = hasher.finalize().into();

        // Verify Merkle proof
        let proof = &signature.proofs[i];
        if !MerkleTree::verify_proof(pk.root, leaf, signature.indices[i], proof) {
            return Ok(false);
        }
    }

    Ok(true)
}

/// Crypto errors
#[derive(Debug, thiserror::Error)]
pub enum CryptoError {
    #[error("Invalid parameters: {0}")]
    InvalidParams(String),
    #[error("Key generation failed: {0}")]
    KeyGeneration(String),
    #[error("Signing failed: {0}")]
    Signing(String),
    #[error("Verification failed: {0}")]
    Verification(String),
}
