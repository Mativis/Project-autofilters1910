# Planejamento único — Ecossistema Visualfil (3 sistemas amarrados)

**Data:** 2026-11-30 · **Status:** em execução · **Versão do contrato:** 1.0.0

## 1. Objetivo

Refazer os sistemas já existentes na pasta, organizando-os em **uma pasta com três sistemas**,
com dados e operações trafegando entre eles em produção:

| Pasta | Sistema | Público | Origem funcional |
|---|---|---|---|
| `visualfil-cloud/` | **Visualfil Cloud** | analistas e planejadores | todas as funções de `visualfil.streamlit.app` |
| `visual-kanban/` | **Visual Kanban** | analistas e confecções | princípio de `visualkanban.streamlit.app` |
| `kanban-confeccao-netlify/` | **Kanban de Prioridades (Netlify) + Admin** | confecções + analistas/admin | visualização por confecção, com demanda escolhida pelo analista |

## 2. Diagnóstico do que existe

- **Repo A (raiz):** `Project-autofilters1910` — Streamlit completo (77 funções mapeadas),
  cliente `nuvem.py`, backend `appscript/VisualfilCloud.gs` v1.4.0, protótipo Netlify e app Reflex.
- **Repo B (`visual_kanban/`):** `visual_kanban` — Kanban operacional com backend próprio
  (`Code.gs` v1.4.0), front-end estático, APK e OTA.
- **Ponte atual:** `enviarkanban` (Streamlit → Code.gs) e `agregado_salvar` + GET `?action=kanban`
  (Cloud → Netlify). São pontes unidirecionais e sem um contrato único: cada sistema normaliza
  prioridade/status/código de confecção do seu jeito.

## 3. Arquitetura de amarração

```
 XLSX (demandas)  →  Visualfil Cloud (análise/agregação)  ── agregado_salvar ──┐
                              │                                                │
                              ├── publicacao_salvar (PUBLICACOES) ──────────────┤
                              │                                                ▼
                              │                                  Kanban Netlify (leitura)
                              │                                  + Admin (publicar por confecção)
                              │                                                ▲
                              └── sincronizar_kanban ──► Visual Kanban          │
                                                          (status/priority)     │
                                                                │               │
                                                                └── kanban_evento_salvar
                                                                    (status de volta) ──┘
```

### Contrato único (`_shared/contrato.py` + `contrato.js`)
Fonte canônica: `codigo_confeccao`, `chave_cartao`, `normalizar_payload`, `decisao_publicacao`,
`evento_status`, `mesclar_eventos`, `kpis`. Testes garantem que Python e JS produzem o mesmo JSON.

### Barramento (extensão do `VisualfilCloud.gs`)
Novas abas: `PUBLICACOES` (demanda ativa por confecção) e `EVENTOS` (status enviados pelo Kanban).
Novas actions POST: `publicacao_salvar`, `publicacao_ler`, `publicacao_historico`,
`kanban_evento_salvar`, `sincronizar_kanban`, `auditoria_salvar`, `auditoria_listar`.
Autenticação server-to-server por `VF_ADMIN_TOKEN` (script property), nunca exposta no browser.
Actions de leitura continuam no `doGet` com `VF_READ_TOKEN` / `VF_CONF_TOKENS_JSON`.

### Visualfil Cloud
Mantém integralmente as 77 funçõesmapeadas (login/permissões, demandas/XLSX, Kanban de Confecção,
Dashboards, Estoque, Projeção Futuro, Projeção por Confecção, All for One, Admin, Painel Online).
Acrescenta a página **📢 Publicação**, que escolhe a demanda exibida nas confecções, sincroniza o
quadro com o Visual Kanban e acompanha eventos/auditoria.

### Visual Kanban
App Streamlit de operação (quadro por prioridade/status, cards, ações em lote, chat, admin de
usuários/confecções), usando o contrato único e o backend `Code.gs`. A ponte `ponte.py` publica
eventos de status no barramento do Cloud, fechando o ciclo Cloud → Kanban → Cloud → Netlify.

### Netlify
Página pública (KPIs, filtros, quadro por prioridade, detalhe, token por confecção) e página de
**Admin super robusta**: login com senha do servidor, cookie assinado HttpOnly, CSRF, rate limit,
bloqueio temporário, auditoria persistida, selection por confecção, publish/unpublish, validação
de demanda, preview, rollback, health-check e gestão de tokens. Functions:
`visualfil-api` (leitura) e `admin-api` (escrita/admin), ambas com proxy server-side.

## 4. Fases de execução

1. ✅ Mapear os 3 sistemas, os 2 backends e os 2 repositórios.
2. ✅ Criar a pasta única com 3 subpastas; clonar o repo B dentro dela (histórico preservado).
3. ✅ Contrato único + testes Python/JS.
4. Escrever o planejamento (este arquivo).
5. Implementar barramento e cliente Python (`nuvem.py` / `ponte.py`).
6. Implementar Cloud (página de Publicação + adaptações de import).
7. Implementar Visual Kanban (app + ponte).
8. Implementar Netlify (página + admin + functions).
9. Validar: sintaxe, testes, dados demo, fluxo ponta a ponta simulado e inspeção visual no browser.
10. Commit nos 2 repositórios e push (produção).

## 5. Critérios de aceite

- `python -m unittest discover -s _shared/testes` → OK (contrato idêntico nas 2 linguagens).
- Todos os `.py` compilam; todos os `.js`/`.mjs` passam `node --check`.
- Cloud, Kanban e Netlify renderizam com dados demo sem backend configurado.
- Uma demanda publicada no Cloud aparece no Kanban (via sync) e no Netlify (via agregado).
- Um status alterado no Kanban chega ao Netlify após sincronização de eventos.
- Admin do Netlify bloqueia acesso sem login e registra auditoria de cada publicação.
- Dois commits (repo A e repo B) com push para os respectivos `origin`.

## 6. Segurança

- URL do Apps Script e tokens admin **nunca** no front; apenas secrets/variáveis de ambiente.
- Admin: cookie HMAC HttpOnly/SameSite, CSRF, rate limit por IP, senha hasheada no servidor.
- Leitura pública: token por confecção (`VF_CONF_TOKENS_JSON`) com filtro no backend.
- Logs de auditoria não expõem senhas/tokens completos.
