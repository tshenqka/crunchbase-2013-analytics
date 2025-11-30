# Crunchbase Startup Ecosystem Analysis (CS 451 Final Project)

This repository contains my **CS 451 final project**: an exploratory analysis of the 2013
Crunchbase startup dataset and an MCP server that allows an LLM (e.g., Claude Desktop)
to interactively “talk to” the dataset via parameterized tools.

The project has two major components:

1. **Jupyter Notebook** – performing data cleaning and exploratory data analysis:
   - Funding trends over time  
   - Startup lifecycle timing  
   - Sector-level dynamics  
   - Investor behavior  
   - Co-investment patterns  
   - “Success” metrics for investors  
2. **MCP Server** – exposing analysis capabilities as interactive tools, enabling
   conversational querying of the dataset.

---

## 1. Dataset

The 2013 Crunchbase snapshot (provided by the course) includes four core tables:

- **`crunchbase-companies.csv`** – company metadata  
- **`crunchbase-rounds.csv`** – funding rounds  
- **`crunchbase-investments.csv`** – which investors invested in which companies  
- **`crunchbase-acquisitions.csv`** – acquisition events  

Light cleaning is performed where appropriate (dropping high-missing or low-utility
columns such as `last_milestone_at`, `price_amount`, etc.).

---

## 2. Repository Structure

```
.
├── data/
│   ├── crunchbase-companies.csv
│   ├── crunchbase-roundrounds.csv
│   ├── crunchbase-investments.csv
│   └── crunchbase-acquisitions.csv
├── crunchbase_full_analysis.ipynb
├── server.py
├── recordings/
│   └── ... screen recordings of MCP interactions
└── README.md
```

- **`crunchbase_full_analysis.ipynb`** — Main EDA notebook.  
- **`server.py`** — MCP server exposing tools.  
- **`recordings/`** — Required demonstration of LLM interacting with the MCP tools.

---

## 3. Notebook Summary

The notebook walks through the dataset in a structured, analytical manner:

### **3.1 Dataset Overview & Cleaning**
- Inspection of columns, datatypes, missing values  
- Light cleaning to remove noisy columns  
- Preparation of cleaned `companies`, `rounds`, `investments`, and `acquisitions` dataframes  

### **3.2 Funding Trends Over Time**
- Yearly funding totals (1995–2013)  
- Average round sizes  
- Funding composition by round type (seed/angel → Series A/B/C)

### **3.3 Startup Lifecycle**
- Time from founding → first funding  
- Time from founding → acquisition  

### **3.4 Startup Survival Funnel**
A simple milestone funnel:
1. All companies  
2. Companies with funding  
3. Companies reaching Series A  
4. Companies acquired  

### **3.5 Sector Dynamics**
- Top sectors by company count  
- Top sectors by total funding  
- Sector-specific lifecycle characteristics (via MCP tools)

### **3.6 Investor Behavior**
- Most active investors  
- Investor portfolios  
- Co-investment patterns + heatmap  
- Investor “success” metrics (≥3 rounds or an acquisition)

### **3.7 Summary & Interpretation**
A synthesized view of:
- Funding growth  
- Lifecycle timing  
- Sector concentration  
- Investor influence  

To run the notebook:

```bash
pip install pandas matplotlib seaborn networkx jupyter
jupyter lab
```

---

## 4. MCP Server (server.py)

The MCP server uses **FastMCP** to expose a suite of tools over the startup dataset.

### **Running the server**

```bash
pip install "mcp[server]" pandas
python server.py
```

It is designed for **stdio** mode which works with **Claude Desktop**, **MCP Inspector**, or
other MCP hosts.

### **Available Tools**

#### 1. **Funding History for a Company**
- Exact or fuzzy-matched company lookup  
- Returns all funding rounds with year, type, amount  

#### 2. **Top Investors by Deal Activity**
- Ranking by total deal count and unique portfolio companies  

#### 3. **Investor Sector Exposure**
- For a given investor:  
  - Which sectors their portfolio is exposed to  
  - Total funding exposure per sector  

#### 4. **Top Investors in Sector**
- For a given sector:  
  - Most active investors  
  - Deal counts and estimated funding exposure  

#### 5. **Investor Success Stats**
- Defines company success as:  
  - ≥ *N* funding rounds **or**  
  - an acquisition  
- Computes portfolio-level success rates for a single investor  

#### 6. **Sector Round Progression**
- For a sector, estimates transition probabilities:  
  - Seed/angel → Series A  
  - Series A → Series B  
  - Series B → Series C  

#### 7. **Top Investors by Success**
- Global ranking of investors by success rate  
- Filters by minimum portfolio size  
- Sorts by success rate, then portfolio size  

---

## 5. Using the MCP Server with Claude Desktop

1. Install Claude Desktop.  
2. Open **Settings → Tools → Add Tool**.  
3. Configure:
   - **Transport:** stdio  
   - **Command:** `python`  
   - **Arguments:** `server.py`  
4. Claude will automatically detect available tools.

Example queries:
- “Show the funding history for Stripe.”  
- “Which sectors is Sequoia most exposed to by dollars?”  
- “In biotech, what’s the Series A → Series B conversion rate?”  
- “Who are the most successful investors with at least 20 portfolio companies?”  

Screen recordings demonstrating these interactions are in the `recordings/` directory.

---

## 6. Limitations & Assumptions

- Dataset is from **2013**, so results reflect that coverage and timeframe.  
- Success metrics are simplified:
  - Number of rounds and acquisition status only  
- Sector classification relies on `category_code`, which can be noisy.  
- Funding exposure distributes a company’s total funding to **all participating investors**.

---

## 7. Reproducibility

To fully reproduce the project:

1. Run the notebook:  
   `crunchbase_full_analysis.ipynb`   
2. Use Claude Desktop to interact with the tools.
   ```jsonc
   {
     "mcpServers": {
       "vc-analysis": {
         "type": "stdio",
         "command": "/path/to/python",
         "args": ["/path/to/server.py"],
         "env": {}
       }
     }
   }
  ```

3. Review screen recordings in `recordings/`.

This completes the **CS 451 final project** requirements.
