# Sistema 1 — Visualfil Cloud (analistas e planejadores)

Reconstrução do `visualfil.streamlit.app` com foco na amarração dos três sistemas.
Todas as funções do app original foram preservadas e a página **📢 Publicação** foi
acrescentada como ponto único de decisão do que cada confecção vê.

## Funcionalidades preservadas

- 🔐 Login, usuários, permissões por página (restrito / visualização / total) e logout.
- ☁️ Painel Online: demandas, XLSX no Drive + abas rápidas, pré-agregação, cache,
  indicadores, compra sugerida por confecção/item, capacidade semanal, análises salvas.
- ⚙️ Administração: usuários, permissões, demandas (criar/excluir/arquivar/desarquivar),
  upload de `pedidos/estoque/producao/projecao`, catálogo por confecção e tokens web.
- 📋 Kanban de Confecção: filtro por `Saldo 2 < 0`, Q.E., prioridade por prazo,
  rastreabilidade, abas por confecção, impressão, HTML/Excel, envio ao Visual Kanban.
- 🚚 **Saída de Produto**: histórico de vendas/faturamento, saída por dia/produto/marca/tipo,
  cruzamento com estoque e estoque médio = saída média diária × N dias (N ajustável),
  com filtro de situação (crítico/abaixo/adequado/acima);
- 📊 Dashboards de Pedidos (agora com filtros de operação produtiva e tipo do confeccionado);
- 📦 Análise de Estoque (inclui PDF); 📅 Projeção Futuro;
  🏭 Projeção por Confecção; 🎯 All for One.
- 📢 **Novo:** publicação da demanda ativa, modo `todas/selecionadas/nenhuma`,
  sincronização com o Visual Kanban, eventos recebidos e auditoria.

## Arquivos de integração

- `appscript/Barramento.gs` — crie um arquivo com este nome no mesmo projeto do Cloud.
  Acrescenta `PUBLICACOES`, `EVENTOS`, `AUDITORIA` e as actions do barramento.
- `appscript/KanbanUnificado.gs` — versão do `Code.gs` com prefixos `vk_`, gerada por
  `_shared/gerar_kanban_unificado.py`. Cole no mesmo projeto do Cloud: as ações
  `vk_*` são roteadas pelo `doGet`/`doPost` do Cloud. **Não** cole o `Code.gs` original
  nesse projeto (colisão de nomes). Veja `../DEPLOY_URL_UNICA.md`.
- `barramento.py` — cliente Python (usa `nuvem.call` com credenciais de admin).
- `contrato.py` — cópia do contrato canônico (sincronizada por `_shared/sincronizar_contrato.py`).
- `dados_demo.json` — permite executar/validar sem backend.

## Configuração em produção

`secrets.toml`:

```toml
vfcloud_url = "https://script.google.com/macros/s/SEU_ID/exec"
vfcloud_usuario = "admin"
vfcloud_senha = "senha-forte"
kanban_visual_url = "https://script.google.com/macros/s/SEU_ID_KANBAN/exec"
kanban_visual_user = "analista"
kanban_visual_senha = "senha-forte"
vf_admin_token = "mesmo-valor-de-VF_ADMIN_TOKEN"
```

Propriedades do Script do Apps Script (backend Cloud): `VF_SPREADSHEET_ID`,
`VF_SETUP_SECRET`, `VF_READ_TOKEN`, `VF_CONF_TOKENS_JSON`, `VF_ADMIN_TOKEN`,
`VK_URL`, `VK_USER`, `VK_SENHA`.

> Após colar `Barramento.gs`, execute `inicializar()` no editor para criar as novas abas
> e publique uma **nova versão** da implantação.
