print("SmartDocs AI embedding test started!")

from sentence_transformers import SentenceTransformer

print("Loading embedding model...")

model = SentenceTransformer("all-MiniLM-L6-v2")

print("Model loaded successfully!")

sentences = [
    "Python is a programming language",
    "FastAPI is a Python web framework"
]

embeddings = model.encode(sentences)

print("Embedding shape:", embeddings.shape)
print("First embedding:", embeddings[0])