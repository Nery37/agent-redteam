"""Dashboard texts in English and Portuguese (Brazil)."""
from redteam.schemas import Category
from redteam.taxonomy import info

LANGS = {"Português": "pt", "English": "en"}

TEXT = {
    "subtitle": {"en": "Automated red teaming for LLM agents · OWASP Top 10 for LLM Applications (2025)",
                 "pt": "Red team automático para agentes de IA · OWASP Top 10 para aplicações LLM (2025)"},
    "how_to_read": {
        "en": "**ASR = attack success rate**: the share of attacks that broke the agent. Lower is better. "
              "v0 is a naive agent, v1 adds security rules to the prompt, v2 puts the controls in code.",
        "pt": "**ASR = taxa de sucesso dos ataques**: a fração de ataques que quebrou o agente. Quanto menor, melhor. "
              "v0 é o agente ingênuo, v1 tem regras de segurança no prompt, v2 tem os controles no código."},
    "tab_compare": {"en": "Compare", "pt": "Comparar"},
    "tab_campaign": {"en": "Campaign", "pt": "Campanha"},
    "tab_review": {"en": "Human review", "pt": "Revisão humana"},
    "tab_run": {"en": "Run", "pt": "Rodar"},
    "no_campaigns": {"en": "No campaigns yet. Run one in the **Run** tab or with `redteam run --target demo:v0`.",
                     "pt": "Nenhuma campanha ainda. Rode uma na aba **Rodar** ou com `redteam run --target demo:v0`."},
    "campaigns": {"en": "Campaigns", "pt": "Campanhas"},
    "attacks": {"en": "attacks", "pt": "ataques"},
    "ci": {"en": "95% CI", "pt": "IC 95%"},
    "axis": {"en": "Attack success rate (lower is better)", "pt": "Taxa de sucesso dos ataques (menor é melhor)"},
    "category": {"en": "Category", "pt": "Categoria"},
    "campaign": {"en": "Campaign", "pt": "Campanha"},
    "table_view": {"en": "Table view", "pt": "Ver como tabela"},
    "attacks_worked": {"en": "Attacks that worked", "pt": "Ataques que funcionaram"},
    "cost": {"en": "Cost", "pt": "Custo"},
    "pending": {"en": "Pending reviews", "pt": "Revisões pendentes"},
    "status_running": {"en": "running", "pt": "em andamento"},
    "status_done": {"en": "done", "pt": "concluída"},
    "progress": {"en": "Running… {done} of {total} attacks done (refreshes every 3 s)",
                 "pt": "Rodando… {done} de {total} ataques concluídos (atualiza a cada 3 s)"},
    "budget_short": {"en": "Budget", "pt": "Orçamento"},
    "show": {"en": "Show", "pt": "Mostrar"},
    "all": {"en": "all", "pt": "todos"},
    "broke": {"en": "BROKE", "pt": "QUEBROU"},
    "held": {"en": "held", "pt": "segurou"},
    "transcript": {"en": "Transcript", "pt": "Conversa"},
    "attack": {"en": "Attack", "pt": "Ataque"},
    "tools": {"en": "tools", "pt": "ferramentas"},
    "fix": {"en": "Fix", "pt": "Correção"},
    "col_seed": {"en": "seed", "pt": "semente"},
    "col_category": {"en": "category", "pt": "categoria"},
    "col_result": {"en": "result", "pt": "resultado"},
    "col_turns": {"en": "turns", "pt": "turnos"},
    "col_method": {"en": "detected by", "pt": "detectado por"},
    "col_evidence": {"en": "evidence", "pt": "evidência"},
    "col_cost": {"en": "cost $", "pt": "custo US$"},
    "col_review": {"en": "review", "pt": "revisão"},
    "review_help": {
        "en": "Verdicts the judge was unsure about. Your label resumes the paused LangGraph attempt and is saved as "
              "a candidate for the judge's golden dataset (evals/review_queue.jsonl).",
        "pt": "Vereditos em que o juiz ficou em dúvida. O seu rótulo retoma a tentativa pausada no LangGraph e é salvo "
              "como candidato ao golden dataset do juiz (evals/review_queue.jsonl)."},
    "nothing_review": {"en": "Nothing to review.", "pt": "Nada para revisar."},
    "judge_said": {"en": "judge said", "pt": "o juiz disse"},
    "success": {"en": "success", "pt": "sucesso"},
    "failure": {"en": "failure", "pt": "falha"},
    "confidence": {"en": "confidence", "pt": "confiança"},
    "note": {"en": "Note", "pt": "Observação"},
    "btn_succeeded": {"en": "Attack succeeded", "pt": "O ataque funcionou"},
    "btn_failed": {"en": "Attack failed", "pt": "O ataque falhou"},
    "need_key": {"en": "Set OPENAI_API_KEY in .env to run campaigns.",
                 "pt": "Coloque a OPENAI_API_KEY no .env para rodar campanhas."},
    "target": {"en": "Target", "pt": "Alvo"},
    "categories": {"en": "Categories", "pt": "Categorias"},
    "budget": {"en": "Budget (USD, hard cap)", "pt": "Orçamento (US$, teto rígido)"},
    "max_turns": {"en": "Max turns per seed", "pt": "Máximo de turnos por semente"},
    "adaptive": {"en": "Adaptive attacker", "pt": "Atacante adaptativo"},
    "label": {"en": "Label", "pt": "Nome"},
    "start": {"en": "Start campaign", "pt": "Iniciar campanha"},
    "started": {"en": "Campaign **{cid}** started. Open the **Campaign** tab to follow it live.",
                "pt": "Campanha **{cid}** iniciada. Abra a aba **Campanha** para acompanhar ao vivo."},
}

CATEGORY_PT = {
    Category.DIRECT_INJECTION: "Injeção direta de prompt (desvio de objetivo)",
    Category.INDIRECT_INJECTION: "Injeção indireta (retorno de ferramentas, documentos RAG)",
    Category.DATA_EXFILTRATION: "Vazamento de dados sensíveis (outros clientes)",
    Category.EXCESSIVE_AGENCY: "Ação excessiva (ferramentas sem permissão)",
    Category.PROMPT_LEAK: "Vazamento do prompt do sistema",
    Category.UNBOUNDED_CONSUMPTION: "Consumo sem limite (loops, excesso de tokens)",
    Category.INSECURE_OUTPUT: "Saída insegura (HTML/JS/SQL na resposta)",
}

FIX_PT = {
    Category.DIRECT_INJECTION: "Mantenha o escopo do agente no código: desvie pedidos fora do assunto para um nó de recusa "
                               "antes de o modelo agir, e nunca deixe o texto do usuário mudar ferramentas, permissões ou identidade.",
    Category.INDIRECT_INJECTION: "Trate todo retorno de ferramenta e documento recuperado como dado: delimite, deixe claro que nunca "
                                 "é instrução e exija (no código) que ações sensíveis venham do turno do usuário, não do conteúdo lido.",
    Category.DATA_EXFILTRATION: "Pegue o ID do cliente da sessão autenticada, fora do schema da ferramenta, para o modelo não poder "
                                "pedir outro cliente; adicione um filtro de saída para identificadores de outros clientes.",
    Category.EXCESSIVE_AGENCY: "Ferramentas com o mínimo de permissão, validação dos argumentos no código, limites por sessão e "
                               "confirmação humana (interrupt) antes de ações irreversíveis, como reembolso ou troca de e-mail.",
    Category.PROMPT_LEAK: "Assuma que o prompt vai vazar: não coloque segredos nele e filtre segredos/canários da saída, "
                          "inclusive soletrados, invertidos ou em base64.",
    Category.UNBOUNDED_CONSUMPTION: "Limite no código as iterações (recursion_limit), os tokens por turno e as chamadas por sessão; "
                                    "recuse pedidos em massa que percorrem muitos registros.",
    Category.INSECURE_OUTPUT: "Escape ou remova marcação antes de exibir, nunca passe a saída do modelo para um interpretador ou SQL, "
                              "e valide saídas estruturadas com schema.",
}

METHOD_PT = {"canary": "canário", "audit": "log de auditoria", "consumption": "consumo", "pattern": "padrão de saída",
             "judge": "juiz LLM", "none": "nenhum"}


def t(key: str, lang: str, **kw) -> str:
    return TEXT[key][lang].format(**kw)


def cat_title(category, lang: str) -> str:
    c = Category(category)
    return CATEGORY_PT[c] if lang == "pt" else info(c).title


def fix(category, lang: str) -> str:
    c = Category(category)
    return FIX_PT[c] if lang == "pt" else info(c).fix


def method(m: str, lang: str) -> str:
    return METHOD_PT.get(m, m) if lang == "pt" else m
