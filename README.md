# 🍀 TREVO Backend — API & Módulo Adaptativo Sofia

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-316192?style=for-the-badge&logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white)

API RESTful do ecossistema **TREVO**, desenvolvida em **FastAPI**, **SQLAlchemy** e **PostgreSQL** para oferecer suporte comportamental, controle de impulsos relacionados a apostas e educação financeira.

O sistema integra autenticação segura, acompanhamento dinâmico de sobriedade (`days_clean`), registro de recaídas, sistema completo de gamificação e a **Sofia** — um motor adaptativo de avaliação de risco, aprendizado de gatilhos e recomendação proativa de intervenções para consumo direto pelo aplicativo mobile (`Trevo-app-mobile`).

---

## 📋 Índice

- [Arquitetura e Estrutura do Projeto](#-arquitetura-e-estrutura-do-projeto)
- [Domínios do Banco de Dados](#-domínios-do-banco-de-dados)
- [Motor Adaptativo Sofia (IA Explicável)](#-motor-adaptativo-sofia-ia-explicável)
- [Camada de Engajamento: Alertas e Missões](#-camada-de-engajamento-alertas-e-missões)
- [Especificação dos Endpoints REST](#-especificação-dos-endpoints-rest)
- [Segurança e Isolamento de Dados](#-segurança-e-isolamento-de-dados)
- [Como Executar Localmente](#-como-executar-localmente)
- [Integração com o Aplicativo Mobile](#-integração-com-o-aplicativo-mobile)

---

## 🏗️ Arquitetura e Estrutura do Projeto

O back-end segue uma arquitetura limpa em camadas, separando roteamento HTTP, contratos de validação, regras de negócio e persistência relacional:

```text
trevo-backend/
├── main.py                        # Ponto de entrada FastAPI, ciclo de vida (lifespan), CORS e registro de rotas
├── requirements.txt               # Dependências do projeto Python
├── .env.example                   # Modelo de variáveis de ambiente
├── .gitignore                     # Arquivos e diretórios ignorados pelo controle de versão
└── app/
    ├── api/
    │   ├── deps.py                # Injeção de sessão do banco (get_db) e autenticação JWT (get_current_user)
    │   └── routes/
    │       └── sofia.py           # Endpoints REST do módulo adaptativo Sofia (/sofia/*)
    ├── db/
    │   └── session.py             # Engine SQLAlchemy, SessionLocal e Base declarativa
    ├── models/
    │   ├── __init__.py            # Registro centralizado de todos os modelos no Base.metadata
    │   ├── user.py                # Entidades User e PasswordResetCode
    │   ├── sobriety_tracking.py   # Entidade SobrietyTracking (linha do tempo de sobriedade)
    │   ├── relapse_log.py         # Entidade RelapseLog (histórico de recaídas)
    │   ├── gamification.py        # Entidades Mission, Trophy, StoreItem e progresso do usuário
    │   └── sofia.py               # Entidades SofiaRiskAssessment, SofiaTriggerPattern e SofiaAssessmentFeedback
    ├── schemas/
    │   └── sofia.py               # Contratos Pydantic de requisição, resposta, fatores, alertas e missões
    └── services/
        ├── sofia.py               # Cálculo explicável de risco, aprendizado de padrões e feedback loop
        └── sofia_engagement.py    # Geração de alertas proativos e ranqueamento de missões gamificadas
```

---

## 🗄️ Domínios do Banco de Dados

O banco relacional em **PostgreSQL** está estruturado em três domínios integrados com integridade referencial em cascata (`ondelete="CASCADE"`):

### 1. Identidade, Sobriedade e Recaídas
* **`users` & `password_reset_codes`:** gestão cadastral, credenciais e fluxos seguros de recuperação de senha.
* **`sobriety_tracking`:** armazena a data de início da jornada (`started_at`) para cálculo dinâmico de dias limpos (`days_clean`).
* **`relapse_logs`:** registra episódios de recaída analisados em janela móvel de 30 dias para calibrar a vulnerabilidade recente.

### 2. Gamificação
* **Catálogo Base (Seed):** `missions`, `trophies` e `store_items`.
* **Progresso Individual:** `user_gamification` (saldo de XP e moedas), `user_mission_completions` (conclusões diárias), `user_trophies` (conquistas desbloqueadas) e `user_purchases` (itens adquiridos).

### 3. Inteligência Adaptativa da Sofia
| Tabela | Descrição | Destaques Técnicos |
| :--- | :--- | :--- |
| **`sofia_risk_assessments`** | Histórico imutável de avaliações de risco do usuário. | Armazena `craving_intensity` (`0–10`), `mood_score` (`1–5`), `trigger_context`, `risk_score` (`0–100`), `risk_level`, `factors` (`JSON`) e `recommended_action`. Possui índice composto em `(user_id, created_at)`. |
| **`sofia_trigger_patterns`** | Memória estatística individual de gatilhos e janelas temporais. | Restrição `UniqueConstraint("user_id", "context_key")` (`trigger:<texto>`, `window:late_night`, `window:weekend`). Mantém `occurrences`, `high_craving_count`, `avg_craving` e `learned_weight` (`0.80` a `1.50`). |
| **`sofia_assessment_feedbacks`** | Registro de eficácia pós-intervenção para cada avaliação. | Armazena `helped` (`boolean`), `post_craving_intensity` (`0–10`) e `notes`, retroalimentando os pesos e recomendações futuras. |

---

## 🧠 Motor Adaptativo Sofia (IA Explicável)

A **Sofia** combina heurísticas comportamentais determinísticas com aprendizado estatístico contínuo por usuário. Em vez de atuar como caixa-preta, toda avaliação retorna a lista exata de fatores (`SofiaRiskFactor`) que compuseram a pontuação.

### 1. Cálculo de Score (`0` a `100`) e Classificação
Partindo de uma linha de base de **`15` pontos**, o motor avalia seis dimensões:

| Dimensão | Código do Fator | Regra de Pontuação |
| :--- | :--- | :--- |
| **Tempo Limpo (`days_clean`)** | `EARLY_STREAK` / `STRONG_STREAK` | `+20` pts se `days_clean < 3`; `-10` pts se `days_clean >= 14`. |
| **Recaídas Recentes (30d)** | `RECENT_RELAPSES` | `+15` pts por recaída nos últimos 30 dias (limite de `+30` pts). |
| **Intensidade da Fissura** | `CRAVING_INTENSITY` | `craving_intensity * 3` (escala `0–10`, até `+30` pts). |
| **Estado Emocional** | `LOW_MOOD` | `+15` pts para humor `1/5`; `+8` pts para humor `2/5`. |
| **Janela Temporal Sensível** | `SENSITIVE_WINDOW` | Base de `+5` pts entre `22h–04h59` (`window:late_night`) ou fins de semana (`window:weekend`), multiplicada por `learned_weight` quando `occurrences >= 2`. |
| **Gatilho Recorrente Aprendido** | `LEARNED_TRIGGER` | `round(8 * learned_weight)` quando o `trigger_context` normalizado possui `occurrences >= 2`. |

**Faixas de Classificação (`risk_level`):**
* 🟢 **`low` (`0–24`):** Cenário estável — foco em consistência e missões diárias.
* 🟡 **`moderate` (`25–49`):** Atenção preventiva — check-in e planejamento de rotina.
* 🟠 **`high` (`50–74`):** Risco elevado — priorização imediata de missões de regulação emocional.
* 🔴 **`critical` (`75–100`):** Atenção máxima — protocolo de pausa imediata de 15 minutos, afastamento de gatilhos e acionamento da rede de apoio.

### 2. Aprendizado Contínuo e Loop de Feedback
* **Calibração de Padrões:** A cada avaliação, a Sofia normaliza o contexto textual, contabiliza episódios de fissura alta (`craving_intensity >= 6`) e atualiza o multiplicador via `clamp(0.85 + (high_craving_count / occurrences) * 0.65, 0.80, 1.50)`.
* **Ajuste por Feedback:** Quando o usuário avalia se a orientação ajudou (`helped`) e informa a fissura posterior (`post_craving_intensity`), o peso do gatilho é ajustado (`-0.05` se `helped=True` e fissura `<= 3`; `+0.08` se `helped=False` e fissura `>= 6`).
* **Adaptação de Conduta:** Caso a taxa histórica de eficácia das intervenções para aquele usuário fique abaixo de `50%`, a Sofia adapta automaticamente o texto de `recommended_action` para sugerir estratégias alternativas (mudança de ambiente físico ou contato com rede de apoio).

---

## 🎯 Camada de Engajamento: Alertas e Missões

Para evitar duplicação de lógica no front-end, o serviço `sofia_engagement.py` entrega alertas e missões prontos para renderização:

* **Alertas Proativos (`alerts`):** Gera cards estruturados com severidade (`info`, `warning`, `urgent`), título, mensagem e `action_label` (`CRITICAL_RISK_GUARD`, `HIGH_RISK_ALERT`, `MODERATE_CHECKIN`, `TRIGGER_CONTEXT_ACTIVE`, `RECURRING_PATTERN_ALERT`).
* **Missões Priorizadas (`recommended_missions`):** Cruza missões ativas com palavras-chave alinhadas ao `risk_level` e ao `trigger_context` (ex.: respiração/pausa em risco alto; rotina/check-in em risco moderado), verifica conclusões do dia (`completed_today`) para evitar repetição redundante e retorna o top 3 ordenado por prioridade (`1–5`).

---

## 🔌 Especificação dos Endpoints REST

Todas as rotas da Sofia estão sob o prefixo **`/sofia`** e exigem autenticação via Bearer Token (`Authorization: Bearer <token>`).

| Método | Endpoint | Status | Descrição |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | `200 OK` | Endpoint público de verificação de disponibilidade da API. |
| `GET` | `/sofia/risk-status` | `200 OK` | Retorna score e nível atual, dias limpos, recaídas (30d), fatores explicáveis, ação recomendada, alertas e missões. |
| `POST` | `/sofia/risk-assessment` | `201 Created` | Registra avaliação (`craving_intensity`, `mood_score`, `trigger_context`, `notes`), atualiza padrões e retorna diagnóstico completo. |
| `GET` | `/sofia/risk-history` | `200 OK` | Lista histórico de avaliações do usuário (`?limit=20`, intervalo `1–100`). |
| `POST` | `/sofia/risk-assessments/{assessment_id}/feedback` | `201 Created` | Registra feedback pós-ação (`helped`, `post_craving_intensity`, `notes`) e recalibra pesos do padrão associado. |
| `GET` | `/sofia/patterns` | `200 OK` | Lista padrões de gatilho e janelas temporais aprendidos ordenados por relevância (`learned_weight`). |

---

## 🔒 Segurança e Isolamento de Dados

* **Autenticação Obrigatória:** Todos os endpoints sob `/sofia` dependem de `get_current_user`. Requisições sem token válido recebem `401 Unauthorized`.
* **Isolamento Estrito por Usuário (`user_id`):** Cada usuário autenticado acessa exclusivamente seus próprios registros de risco, padrões e histórico. Tentativas de envio de feedback para avaliações inexistentes ou pertencentes a outro usuário retornam `404 Not Found`.

---

## 🚀 Como Executar Localmente

### 1. Pré-requisitos
* Python `3.11+`
* PostgreSQL ativo

### 2. Instalação e Configuração
```bash
# Clone o repositório
git clone https://github.com/CoddeLk/trevo-backend.git
cd trevo-backend

# Crie e ative o ambiente virtual
python -m venv .venv
# Windows (Git Bash):
source .venv/Scripts/activate
# Linux / macOS:
# source .venv/bin/activate

# Instale as dependências
pip install -r requirements.txt
```

### 3. Variáveis de Ambiente
Crie um arquivo `.env` na raiz do projeto (baseado no `.env.example`) configurando a string de conexão do PostgreSQL e os parâmetros de autenticação JWT:
```env
DATABASE_URL=postgresql://usuario:senha@localhost:5432/trevo_db
SECRET_KEY=sua_chave_secreta_aqui
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

### 4. Iniciar o Servidor
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```
* **Swagger UI (Documentação Interativa):** `http://localhost:8000/docs`
* **ReDoc:** `http://localhost:8000/redoc`

---

## 📱 Integração com o Aplicativo Mobile

Ao conectar o **`Trevo-app-mobile`** em ambiente local:
1. Inicie o Uvicorn com `--host 0.0.0.0` para aceitar conexões da rede local.
2. Em **emulador Android**, aponte a base URL da API para `http://10.0.2.2:8000`.
3. Em **dispositivo físico via Wi-Fi**, utilize o IPv4 local da máquina host (ex.: `http://192.168.x.x:8000`) com a porta `8000` liberada no firewall.
