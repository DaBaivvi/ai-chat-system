from pathlib import Path

# 项目根目录
BASE_DIR = Path(__file__).resolve().parents[2]

# 数据目录
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
INDEX_DIR = DATA_DIR / "index"

# 输出文件
CHUNKS_FILE = PROCESSED_DIR / "chunks.json"
FAISS_INDEX_FILE = INDEX_DIR / "faiss.index"
RECIPES_FILE = PROCESSED_DIR / "recipes.json"

# Embedding 模型
EMBED_MODEL_NAME = "BAAI/bge-small-en"

# Chunk 参数
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

# 默认检索参数
TOP_K = 4

# 当前要处理的论文
TARGET_PDF_NAME = "Advanced Materials - 2026 - Lu - Text Mining of CVD Synthesis Recipes for 2D Materials.pdf"
TARGET_SOURCE_NAME = "Lu et al., 2026"