# Agentic Document Extraction

## Introduction

Bulk document processing service using vision models and agentic workflows to extract and store data from invoices, purchase orders, and business documents. This system combines fine-tuned open-source vision models with Claude-powered agents to automate invoice processing at zero API cost.

![Document Processing Workflow](image.png)

## Agent Architecture

**Document Agent (Liquid AI: LFM2-VL-1.6B)**: Production vision model for extracting structured JSON from document images. Open-source Liquid AI model fine-tuned on Malaysian business documents. Zero API cost, runs on local GPU .

**Database Agent (Claude Haiku-4-5)**: Handles database operations with 100+ CLI skills. Verifies suppliers/customers, classifies document types, and creates database records. Uses Anthropic Agent Skills architecture for complex multi-step workflows.

**MCP (Model Context Protocol)**: Provides database context to Database Agent. Connects to MariaDB for real-time supplier/customer verification without hardcoding credentials.

**S3 Storage**: Document archival and retrieval. Stores original PDFs/images with metadata, enables audit trail, and serves as backup for OCR re-processing if needed.

## Business Impact

**Problem**: 
- Manual invoice/PO processing wastes 10-15 hours/week per admin
- causes data entry errors
- loses institutional knowledge during staff turnover

**Solution**: Automated S3-based data pipeline processes 100+ documents in parallel.

**Results**:
- 10 invoices processed in 3 minutes
- 70% labor cost reduction
- Eliminates peak load bottlenecks

## Watch the demo

<a href="https://www.youtube.com/watch?v=ElJkoexTEBk">
  <img src="https://img.youtube.com/vi/ElJkoexTEBk/maxresdefault.jpg" alt="Agentic Document Processing Demo" width="50%" />
</a>

## Model Comparison

**Claude Haiku vs LFM2-VL-1.6B (Before Fine-tuning)**

| Metric | Claude Haiku-4-5 | LFM2-VL-1.6B (Base) | LFM2-VL-1.6B (Fine-tuned) |
|--------|------------------|---------------------|---------------------------|
| **Accuracy** | 95%+ | 82% | 95%+ |
| **Pricing** | Input: $1/MTok<br>Output: $5/MTok | $0.00 (infra only) | $0.00 (infra only) |
| **Cost (100 docs)** | $0.80 (API) | $0.00 | $0.00 |
| **JSON Parsing** | 100% valid | 82% valid (syntax errors) | 95%+ valid |
| **Deployment** | API call | Local server / Modal GPU | Local server / Cloud GPU |
| **Fine-tuning** | Not available | LoRA fine-tuning | LoRA fine-tuned |

## App Architecture

![Agentic Architecture](workflow_agentic.png)

Multi-agent system with specialized roles: Document Agent extracts JSON using vision AI, Database Agent orchestrates CLI skills for database operations, connected via MCP for context and S3 for storage.


## Development Workflow

**Step 1: Build Agents**
- Define agent roles and responsibilities
- Configure models (LFM2-VL for extract text, Claude Haiku for orchestration)
- Write system prompts with clear task instructions

**Step 2: Fine-Tune Vision Model**
- Generate training data (200+ example type of documents)
- Create JSONL format with image paths and JSON outputs
- Fine-tune LFM2-VL-1.6B using LoRA ( Modal.com GPU )
- Replace baseline model with fine-tuned checkpoint

**Step 3: Build Tools for Agents**
- Create CLI skills (Python scripts with JSON output)
- Write SKILL.md with YAML frontmatter for progressive loading
- Test skills independently via command line

**Step 4: Connect Infrastructure**
- Configure MCP for database context
- Set up S3 for document storage
- Link agents via JSON data handoff


**Step 5: Test & Evaluate**
**Step 6: Monitor & Validate



## Fine tuning process (Liquid AI: LFM2-VL-1.6B)

### Training Data
- **152 training samples**, 50 validation samples
- Document types: Purchase Orders (34), Delivery Orders (36), Purchase Invoices (36), Discrepancy Reports (45), Quality Inspection (40)
- Images resized to 1024px max, JPEG quality 85, base64-encoded in JSONL

### Model & Method
- **Base**: LiquidAI LFM2-VL-1.6B (1.58B parameters, 3.2 GB)
- **LoRA**: r=8, alpha=16, 3.5M trainable params (0.22% of model)
- **Training**: 3 epochs, 30 steps, batch size 16 (gradient accumulation)
- **Hyperparameters**: LR 5e-4, warmup 10%, AdamW 8-bit, bfloat16

### Infrastructure
- **GPU**: Nvidia A100-80GB on Modal.com
- **Cost**: $0.14 (3 minutes 26 seconds total)
- **Speed**: 6x faster than T4 ($2.50/hour vs $0.59/hour)

### Results
- **Loss reduction**: 12.975 → 10.171 (21.6% improvement)
- **Training time**: 2min 54sec (174.9s)
- **Throughput**: 2.6 samples/sec, 0.172 steps/sec
- **Tokens processed**: 992,598 total

### Deployment
```bash
# Download fine-tuned model from Modal
modal volume get lfm2-training lfm2_finetuned ./checkpoint/

# Local inference
python
from transformers import AutoModelForImageTextToText, AutoProcessor
model = AutoModelForImageTextToText.from_pretrained("./checkpoint/lfm2_finetuned")
processor = AutoProcessor.from_pretrained("./checkpoint/lfm2_finetuned")
```


## Conclusion

**Cost Optimization Strategy**: Fine-tuning open-source models eliminates API costs while maintaining high accuracy. The LFM2-VL-1.6B model, when trained on clean data with proper prompts and sufficient samples (200+ documents), achieves 95%+ accuracy. 

**Architecture Benefits**:
- Document Agent (LFM2-VL) focuses solely on visual extraction - a single, well-defined task
- Database Agent (Claude Haiku) handles complex multi-step workflows, business logic, and database operations
- This separation allows each agent to excel at its specialized role

**Key Success Factors**:
1. **Clean Training Data**: Manual annotations to generate training examples, not base model outputs
2. **Sufficient Training**: More diverse samples across document types, 8-10 epochs for convergence
3. **Prompt Engineering**: Clear, structured prompts with JSON schema examples
4. **Agent Specialization**: Vision model for extraction only, LLM agent for complex reasoning

