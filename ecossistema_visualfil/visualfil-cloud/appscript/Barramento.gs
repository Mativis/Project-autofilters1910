/**
 * Barramento de integração do ecossistema Visualfil
 * =================================================
 * Cole ESTE arquivo junto com VisualfilCloud.gs no MESMO projeto do Apps Script.
 * Ele NÃO substitui o backend existente: apenas acrescenta as ações que ligam
 * Visualfil Cloud -> Visual Kanban -> Kanban Netlify -> Visualfil Cloud.
 *
 * Configuração adicional (Propriedades do Script):
 *   VF_ADMIN_TOKEN  - segredo server-to-server (Netlify Functions / Code.gs)
 *   VK_URL          - URL /exec do Apps Script do Visual Kanban
 *   VK_USER         - usuário analista no Visual Kanban
 *   VK_SENHA        - senha do analista no Visual Kanban
 *
 * Abas criadas por _barramentoInicializar():
 *   PUBLICACOES - id, demanda_id, nome_demanda, ativa, modo, confeccoes, token,
 *                 notas, publicado_por, atualizado_em, versao
 *   EVENTOS     - chave, status, atualizado_em, origem, detalhe
 *   AUDITORIA   - id, data, ator, acao, alvo, detalhe, ip
 */
var VF_BARRAMENTO_VERSAO = '1.2.0';

var VF_BARRAMENTO_ACOES = {
  publicacao_salvar: 1,
  publicacao_ler: 1,
  publicacao_historico: 1,
  kanban_evento_salvar: 1,
  eventos_listar: 1,
  sincronizar_kanban: 1,
  tokens_web_listar: 1,
  token_web_salvar: 1,
  token_web_excluir: 1,
  demandas_admin: 1,
  agregado_admin: 1,
  auditoria_salvar: 1,
  auditoria_listar: 1,
  barramento_saude: 1
};

function _barramentoInicializar() {
  // Este arquivo é um complemento: depende das funções do VisualfilCloud.gs.
  // Se foi colado em um projeto novo (arquivo padrão "Código.gs"), o setup falha
  // aqui com um erro pouco claro. Falhamos com uma instrução objetiva.
  if (typeof _garantirCabecalhos !== 'function' || typeof _aba !== 'function') {
    throw new Error(
      'Barramento.gs precisa estar no MESMO projeto Apps Script do VisualfilCloud.gs. ' +
      'Abra o projeto do Cloud, crie um arquivo chamado Barramento.gs, cole este código ' +
      'nele e execute inicializar() novamente. Não cole sobre o arquivo padrão "Código.gs".'
    );
  }
  _garantirCabecalhos('PUBLICACOES', [
    'id', 'demanda_id', 'nome_demanda', 'ativa', 'modo', 'confeccoes', 'token',
    'notas', 'publicado_por', 'atualizado_em', 'versao'
  ]);
  _garantirCabecalhos('EVENTOS', ['chave', 'status', 'atualizado_em', 'origem', 'detalhe']);
  _garantirCabecalhos('AUDITORIA', ['id', 'data', 'ator', 'acao', 'alvo', 'detalhe', 'ip']);
}

/** Aceita token de servidor OU usuário/senha de administrador do Cloud. */
function _barramentoAutorizar(p) {
  p = p || {};
  var segredo = String(PropertiesService.getScriptProperties().getProperty('VF_ADMIN_TOKEN') || '').trim();
  var recebido = String(p.token || p.admin_token || p.senha_servidor || '').trim();
  if (segredo && recebido && recebido === segredo) {
    return { ok: true, ator: 'server-token', escopo: 'admin' };
  }
  var user = _autenticar(
    String(p.cred_usuario || p.usuario || p.user || ''),
    String(p.cred_senha || p.senha || '')
  );
  if (user && (_ehAdmin(user) || String(user.admin) === 'true')) {
    return { ok: true, ator: String(user.usuario || 'admin'), escopo: 'admin' };
  }
  return { ok: false, erro: 'Acesso negado ao barramento: token de servidor ou administrador inválido.' };
}

function _barramentoTokenAdmin(p) {
  var segredo = String(PropertiesService.getScriptProperties().getProperty('VF_ADMIN_TOKEN') || '').trim();
  var recebido = String((p || {}).token || '').trim();
  return Boolean(segredo && recebido && recebido === segredo);
}

function _barramentoAuditar(ator, acao, alvo, detalhe, ip) {
  try {
    var texto = typeof detalhe === 'string' ? detalhe : JSON.stringify(detalhe || {});
    if (texto.length > 4000) texto = texto.slice(0, 4000) + '…';
    var id = 'AUD-' + Utilities.getUuid().slice(0, 8);
    _aba('AUDITORIA').salvar({
      id: id,
      data: new Date().toISOString(),
      ator: String(ator || 'sistema').slice(0, 80),
      acao: String(acao || '').slice(0, 80),
      alvo: String(alvo || '').slice(0, 180),
      detalhe: texto,
      ip: String(ip || '').slice(0, 80)
    }, 'id', id);
  } catch (e) {
    // Auditoria nunca pode impedir a operação principal.
    Logger.log('Falha ao auditar: ' + e.message);
  }
}

function _barramentoPublicacaoAtiva() {
  var linhas = _aba('PUBLICACOES').getData();
  for (var i = 0; i < linhas.length; i++) {
    var linha = linhas[i] || {};
    if (String(linha.id || '') !== 'ATIVA') continue;
    var ativa = String(linha.ativa || 'SIM').toUpperCase() !== 'NAO';
    var pub = {
      id: 'ATIVA',
      demanda_id: String(linha.demanda_id || ''),
      nome_demanda: String(linha.nome_demanda || ''),
      ativa: ativa,
      modo: String(linha.modo || 'todas'),
      confeccoes: String(linha.confeccoes || '').split('|').filter(Boolean),
      token: String(linha.token || ''),
      notas: String(linha.notas || ''),
      publicado_por: String(linha.publicado_por || ''),
      atualizado_em: String(linha.atualizado_em || ''),
      versao: String(linha.versao || '')
    };
    return pub;
  }
  return null;
}

function _barramentoCodigoConfeccao(nome) {
  var s = String(nome || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase();
  s = s.replace(/[^A-Z0-9]+/g, ' ').replace(/\s+/g, ' ').trim();
  return s ? s.replace(/ /g, '-').substring(0, 60) : 'SEM-CONFECCAO';
}

function _barramentoStatus(valor) {
  var s = String(valor || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  if (s === 'a produzir' || s === 'produzir' || s === 'pendente') return 'Pendente';
  if (s === 'em producao' || s === 'em andamento') return 'Em andamento';
  if (s === 'pronto') return 'Pronto';
  if (s === 'entregue') return 'Entregue';
  return '';
}

function _barramentoPrioridade(valor) {
  var s = String(valor || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  if (s === 'atrasado') return 'Atrasado';
  if (s === 'alta' || s === 'urgente') return 'Alta';
  if (s === 'media' || s === 'média') return 'Média';
  return 'Baixa';
}

/** Concede/atualiza token de leitura às confecções selecionadas na publicação. */
function _barramentoGarantirTokens(confeccoes) {
  var mapa = _lerTokensConf();
  var alterado = false;
  (confeccoes || []).forEach(function (nome) {
    var encontrado = '';
    Object.keys(mapa).some(function (tok) {
      var ent = mapa[tok];
      var lista = _confsDoToken(ent).map(_normConf);
      if (lista.indexOf(_normConf(nome)) >= 0) { encontrado = tok; return true; }
      return false;
    });
    if (!encontrado) {
      encontrado = _gerarTokenWeb();
      mapa[encontrado] = { confeccoes: [nome], ativo: true, atualizado_em: new Date().toISOString() };
      alterado = true;
    }
  });
  if (alterado) _salvarTokensConf(mapa);
  return mapa;
}

/** Grava eventos de status na aba EVENTOS (usado pela ponte e pela sincronização). */
function _barramentoSalvarEventos(eventos, origemPadrao) {
  var salvos = 0;
  var ignorados = 0;
  var recebidos = 0;
  (eventos || []).slice(0, 500).forEach(function (ev) {
    recebidos++;
    ev = ev || {};
    var chave = String(ev.chave || '').trim();
    var status = _barramentoStatus(ev.status);
    if (!chave || !status) { ignorados++; return; }
    _aba('EVENTOS').salvar({
      chave: chave,
      status: status,
      atualizado_em: String(ev.atualizado_em || new Date().toISOString()),
      origem: String(ev.origem || origemPadrao || 'visual-kanban').slice(0, 80),
      detalhe: typeof ev.detalhe === 'string' ? ev.detalhe.slice(0, 1000) : ''
    }, 'chave', chave);
    salvos++;
  });
  return { recebidos: recebidos, salvos: salvos, ignorados: ignorados };
}

function _barramentoDespachar(acao, p) {
  if (!VF_BARRAMENTO_ACOES[acao]) return null;
  var auth = _barramentoAutorizar(p);
  if (!auth.ok) return _ok({ ok: false, erro: auth.erro });

  // Instalações antigas podem ter as abas sem cabeçalho: o _aba() cria a aba
  // vazia e o salvar não grava coluna alguma. Corrige automaticamente.
  try {
    if (_aba('PUBLICACOES').cabecalhos().indexOf('demanda_id') < 0) _barramentoInicializar();
  } catch (erroInit) {}

  try {
    if (acao === 'publicacao_salvar') {
      var demanda = String(p.demanda_id || '').trim();
      var demandas = _aba('DEMANDAS').getData();
      var encontrada = null;
      for (var i = 0; i < demandas.length; i++) {
        if (String(demandas[i].id || '') === demanda) { encontrada = demandas[i]; break; }
      }
      if (!encontrada) throw new Error('Demanda não encontrada.');
      if (String(encontrada.arquivada || '').toUpperCase() === 'SIM') {
        throw new Error('Não é possível publicar uma demanda arquivada.');
      }
      var modo = String(p.modo || 'todas').toLowerCase();
      if (['todas', 'selecionadas', 'nenhuma'].indexOf(modo) < 0) {
        throw new Error('Modo inválido: use todas, selecionadas ou nenhuma.');
      }
      var confs = Array.isArray(p.confeccoes) ? p.confeccoes : String(p.confeccoes || '').split(',');
      confs = confs.map(function (c) { return String(c || '').trim(); }).filter(Boolean);
      if (modo === 'selecionadas' && !confs.length) {
        throw new Error('Informe ao menos uma confecção no modo "selecionadas".');
      }
      var aggs = _aba('AGREGADOS').getData().filter(function (a) { return String(a.demanda_id || '') === demanda; });
      if (!aggs.length) throw new Error('A demanda ainda não tem pré-agregação salva.');
      // Nomes de confecções fora do agregado são aceitos como aliases: o backend
      // do Visual Kanban resolve o código estável no cadastro de confecções.
      var tokens = _barramentoGarantirTokens(confs);
      var token = (confs.length && modo === 'selecionadas')
        ? (Object.keys(tokens).filter(function (t) {
            return _confsDoToken(tokens[t]).map(_normConf).indexOf(_normConf(confs[0])) >= 0;
          })[0] || '')
        : '';
      var agora = new Date().toISOString();
      _aba('PUBLICACOES').salvar({
        id: 'ATIVA',
        demanda_id: demanda,
        nome_demanda: String(encontrada.nome || ''),
        ativa: String(p.ativa === false || p.ativa === 'NAO' ? 'NAO' : 'SIM'),
        modo: modo,
        confeccoes: confs.join('|'),
        token: token,
        notas: String(p.notas || '').slice(0, 500),
        publicado_por: String(p.publicado_por || auth.ator),
        atualizado_em: agora,
        versao: VF_BARRAMENTO_VERSAO
      }, 'id', 'ATIVA');
      _barramentoAuditar(auth.ator, 'publicacao_salvar', demanda + ' (' + modo + ')', {
        confeccoes: confs, ativa: p.ativa !== false, token_gerado: Boolean(token)
      }, p.ip);
      var gravada = _barramentoPublicacaoAtiva();
      if (!gravada) {
        throw new Error(
          'A publicação não foi gravada: a aba PUBLICACOES está sem cabeçalhos. ' +
          'Execute inicializar() no editor do Apps Script e publique nova versão.'
        );
      }
      return _ok({
        publicacao: gravada,
        token_leitura: token,
        aviso: token ? 'Token de leitura criado/atualizado para as confecções selecionadas.' : ''
      });
    }

    if (acao === 'demandas_admin') {
      var ativas = _aba('DEMANDAS').getData().filter(function (d) {
        return String(d.arquivada || '').toUpperCase() !== 'SIM';
      });
      return _ok({ demandas: ativas });
    }

    if (acao === 'tokens_web_listar') return _acaoTokensWebListar();
    if (acao === 'token_web_salvar') return _acaoTokenWebSalvar(p);
    if (acao === 'token_web_excluir') return _acaoTokenWebExcluir(p);

    if (acao === 'agregado_admin') {
      if (!String(p.demanda_id || '').trim()) throw new Error('Informe demanda_id.');
      var respostaAgg = _acaoAgregadoLer({ demanda_id: String(p.demanda_id).trim() });
      var conteudo = JSON.parse(respostaAgg.getContent());
      if (!conteudo.ok) return _ok({ ok: false, erro: conteudo.erro || 'Falha ao ler agregado.' });
      return _ok({ ok: true, payload: conteudo });
    }

    if (acao === 'publicacao_ler') {
      var pub = _barramentoPublicacaoAtiva();
      var dadosPub = pub || {
        id: 'ATIVA', demanda_id: '', nome_demanda: '', ativa: false,
        modo: 'nenhuma', confeccoes: [], token: '', notas: '',
        publicado_por: '', atualizado_em: '', versao: VF_BARRAMENTO_VERSAO
      };
      return _ok({ publicacao: dadosPub, versao: VF_BARRAMENTO_VERSAO });
    }

    if (acao === 'publicacao_historico' || acao === 'auditoria_listar') {
      var linhas = _aba('AUDITORIA').getData();
      var filtradas = acao === 'publicacao_historico'
        ? linhas.filter(function (r) { return String(r.acao || '').indexOf('publicacao') === 0; })
        : linhas;
      filtradas.sort(function (a, b) { return String(b.data || '').localeCompare(String(a.data || '')); });
      return _ok({ registros: filtradas.slice(0, Number(p.limite || 200)), total: filtradas.length });
    }

    if (acao === 'auditoria_salvar') {
      _barramentoAuditar(
        String(p.ator || auth.ator), String(p.acao || 'auditoria'), String(p.alvo || ''),
        String(p.detalhe || ''), p.ip
      );
      return _ok({ registrado: true });
    }

    if (acao === 'kanban_evento_salvar') {
      var brutos = Array.isArray(p.eventos) ? p.eventos : [p];
      var contagem = _barramentoSalvarEventos(brutos, auth.ator);
      _barramentoAuditar(auth.ator, 'kanban_evento_salvar', String(contagem.salvos) + ' evento(s)', contagem, p.ip);
      return _ok(contagem);
    }

    if (acao === 'eventos_listar') {
      var evs = _aba('EVENTOS').getData();
      evs.sort(function (a, b) { return String(b.atualizado_em || '').localeCompare(String(a.atualizado_em || '')); });
      return _ok({ eventos: evs.slice(0, Number(p.limite || 200)), total: evs.length });
    }

    if (acao === 'sincronizar_kanban') {
      var props = PropertiesService.getScriptProperties();
      var url = String(props.getProperty('VK_URL') || '').trim();
      var user = String(props.getProperty('VK_USER') || 'admin').trim();
      if (!url) {
        throw new Error('Configure VK_URL nas propriedades do script.');
      }
      // Como o Kanban unificado roda neste mesmo projeto, criamos uma sessão
      // interna de analista. Isso elimina a dependência de VK_SENHA (que pode
      // divergir da senha real do usuário em VK_Usuarios).
      var analista = vk_buscarUsuario(user);
      if (!analista || String(analista.perfil || '') !== 'Analista' || !vk_bool(analista.ativo)) {
        throw new Error('VK_USER deve ser um analista ativo em VK_Usuarios. Configurado: ' + user);
      }
      var sessaoToken = (Utilities.getUuid() + Utilities.getUuid()).replace(/-/g, '');
      vk_anexar(VK_ABAS.SESSOES, {
        token: sessaoToken,
        user: analista.user,
        perfil: analista.perfil,
        codigo_confeccao: analista.codigo_confeccao || '',
        criado_em: new Date(),
        expira_em: new Date(Date.now() + 12 * 3600 * 1000)
      });
      var demandaId = String(p.demanda_id || '').trim();
      if (!demandaId) {
        var pubAtiva = _barramentoPublicacaoAtiva();
        demandaId = pubAtiva ? pubAtiva.demanda_id : '';
      }
      if (!demandaId) throw new Error('Nenhuma demanda publicada para sincronizar.');
      var respostaAgg = JSON.parse(_acaoAgregadoLer({ demanda_id: demandaId }).getContent());
      if (!respostaAgg.ok) throw new Error(respostaAgg.erro || 'Falha ao ler agregado.');
      var dadosAgg = respostaAgg.dados || {};
      var cards = dadosAgg.cards || dadosAgg.pedidos || dadosAgg.kanban || [];
      if (!Array.isArray(cards)) cards = Object.keys(cards).map(function (k) { return cards[k]; });
      var registros = cards.map(function (c, idx) {
        c = c || {};
        var confeccao = String(c.confeccao || c.fornecedor || 'Sem Confecção');
        var codigo = String(c.cod_confec || c.codigo || _barramentoCodigoConfeccao(confeccao));
        return {
          pedido: String(c.pedido || c.Compra || ''),
          cod_confec: codigo,
          produto: String(c.produto || c.item || ''),
          qtd: Number(c.qtd || 0),
          saldo: Number(c.saldo || 0),
          dt_entrega: String(c.dt_entrega || c.entrega || ''),
          confeccao: confeccao,
          marca: String(c.marca || ''),
          prioridade: _barramentoPrioridade(c.prioridade),
          qe: Number(c.qe || 0),
          Classificacao: String(c.classificacao || ''),
          chave: String(c.chave || (c.pedido + '|' + codigo + '|' + (c.produto || c.item || '') + (idx ? '#' + idx : '')))
        };
      });
      if (!registros.length) throw new Error('A demanda publicada não contém cartões para sincronizar.');
      var corpo = {
        action: 'vk_enviarkanban',
        token: sessaoToken,
        user: analista.user,
        dados: registros,
        modo: String(p.modo || 'parcial'),
        resetar_status: p.resetar_status === true
      };
      var retorno = UrlFetchApp.fetch(url, {
        method: 'post',
        contentType: 'application/json',
        payload: JSON.stringify(corpo),
        muteHttpExceptions: true,
        followRedirects: true
      });
      var texto = retorno.getContentText();
      var resultado = {};
      try { resultado = JSON.parse(texto); } catch (e) { resultado = { ok: false, erro: texto.slice(0, 200) }; }

      // Traz de volta a posição atual de cada pedido no Visual Kanban. O GET do
      // Cloud mescla estes eventos nos cards, e a Netlify passa a mostrar o
      // mesmo status (ex.: "Pendente" -> "Pronto").
      var statusImportados = 0;
      try {
        var lista = vk_executar({
          postData: { contents: JSON.stringify({ action: 'listarpedidos', token: sessaoToken }) }
        }, 'POST');
        if (lista && lista.ok && Array.isArray(lista.pedidos)) {
          var eventos = lista.pedidos.map(function (item) {
            return {
              chave: String(item.chave || ''),
              status: String(item.status || ''),
              atualizado_em: String(item.status_em || new Date().toISOString()),
              origem: 'sincronizar_kanban'
            };
          });
          statusImportados = _barramentoSalvarEventos(eventos, 'sincronizar_kanban').salvos;
        }
      } catch (erroLeitura) {
        Logger.log('Falha ao importar status do Kanban: ' + String(erroLeitura && erroLeitura.message || erroLeitura));
      }

      _barramentoAuditar(auth.ator, 'sincronizar_kanban', demandaId, {
        enviados: registros.length, ok: Boolean(resultado.ok),
        total: resultado.total || 0, modo: corpo.modo,
        status_importados: statusImportados
      }, p.ip);
      return _ok({
        demanda_id: demandaId,
        enviados: registros.length,
        modo: corpo.modo,
        autenticacao: 'sessao-interna',
        versao_barramento: VF_BARRAMENTO_VERSAO,
        status_importados: statusImportados,
        resposta_kanban: resultado
      });
    }

    if (acao === 'barramento_saude') {
      return _ok({
        versao_barramento: VF_BARRAMENTO_VERSAO,
        versao_cloud: VF_VERSAO,
        sincronizacao_autenticacao: 'sessao-interna',
        hora: new Date().toISOString(),
        abas: {
          demandas: _aba('DEMANDAS').getData().length,
          agregados: _aba('AGREGADOS').getData().length,
          publicacoes: _aba('PUBLICACOES').getData().length,
          eventos: _aba('EVENTOS').getData().length,
          auditoria: _aba('AUDITORIA').getData().length
        },
        publicacao: _barramentoPublicacaoAtiva(),
        integracao_kanban_configurada: Boolean(PropertiesService.getScriptProperties().getProperty('VK_URL'))
      });
    }
  } catch (erro) {
    return _ok({ ok: false, erro: String(erro && erro.message || erro) });
  }

  return _ok({ ok: false, erro: 'Ação de barramento não implementada: ' + acao });
}

/** Aplica os eventos do Kanban sobre os cartões devolvidos pelo GET do Cloud. */
function _barramentoMesclarEventos(payload) {
  try {
    var eventos = _aba('EVENTOS').getData();
    if (!eventos.length) return payload;
    var mapa = {};
    eventos.forEach(function (ev) {
      var chave = String(ev.chave || '');
      if (!chave) return;
      var anterior = mapa[chave];
      if (!anterior || String(ev.atualizado_em || '') >= String(anterior.atualizado_em || '')) {
        mapa[chave] = ev;
      }
    });
    var alvos = [];
    if (payload.dados && Array.isArray(payload.dados.cards)) alvos.push(payload.dados.cards);
    if (Array.isArray(payload.cards)) alvos.push(payload.cards);
    var aplicados = 0;
    alvos.forEach(function (cards) {
      cards.forEach(function (c) {
        var ev = mapa[String(c.chave || '')];
        if (!ev) return;
        c.status = String(ev.status || c.status || 'Pendente');
        c.status_atualizado_em = String(ev.atualizado_em || '');
        c.status_origem = String(ev.origem || 'visual-kanban');
        aplicados++;
      });
    });
    if (payload.dados) payload.dados.eventos_aplicados = aplicados;
    payload.eventos_aplicados = aplicados;
  } catch (e) {
    Logger.log('Falha ao mesclar eventos: ' + e.message);
  }
  return payload;
}

/** Leituras públicas/controladas do barramento (via GET do Web App). */
function _barramentoGet(acao, p, callback) {
  p = p || {};
  if (acao === 'publicacao') {
    try {
      if (_aba('PUBLICACOES').cabecalhos().indexOf('demanda_id') < 0) _barramentoInicializar();
    } catch (erroInit) {}
    var auth = _resolverLeitura(p);
    if (!auth.ok) return _saidaJson({ ok: false, erro: auth.erro }, callback);
    var pub = _barramentoPublicacaoAtiva();
    var resposta = {
      ok: true,
      versao: VF_BARRAMENTO_VERSAO,
      perfil: auth.tipo,
      publicacao: pub ? {
        demanda_id: pub.demanda_id,
        nome_demanda: pub.nome_demanda,
        ativa: pub.ativa,
        modo: pub.modo,
        atualizado_em: pub.atualizado_em,
        confeccoes: auth.tipo === 'admin' || auth.tipo === 'aberto' ? pub.confeccoes : (auth.confeccoes || [])
      } : { demanda_id: '', ativa: false, modo: 'nenhuma', confeccoes: [] }
    };
    if (auth.tipo === 'conf' && pub) {
      var alvos = pub.confeccoes.map(_barramentoCodigoConfeccao);
      var meus = (auth.confeccoes || []).map(_barramentoCodigoConfeccao);
      var escolhida = pub.modo === 'todas' || meus.some(function (c) { return alvos.indexOf(c) >= 0; });
      resposta.exibir = pub.ativa && (pub.modo === 'todas' || escolhida);
      resposta.motivo = resposta.exibir ? 'autorizado' : 'fora-da-selecao';
    } else {
      resposta.exibir = Boolean(pub && pub.ativa && pub.demanda_id);
      resposta.motivo = resposta.exibir ? 'autorizado' : 'sem-publicacao';
    }
    return _saidaJson(resposta, callback);
  }

  if (acao === 'eventos' || acao === 'saude') {
    if (!_barramentoTokenAdmin(p)) {
      return _saidaJson({ ok: false, erro: 'Ação restrita ao token de servidor.' }, callback);
    }
    if (acao === 'eventos') {
      var evs = _aba('EVENTOS').getData();
      evs.sort(function (a, b) { return String(b.atualizado_em || '').localeCompare(String(a.atualizado_em || '')); });
      return _saidaJson({ ok: true, eventos: evs.slice(0, 200), total: evs.length }, callback);
    }
    return _saidaJson({ ok: true, versao: VF_BARRAMENTO_VERSAO, hora: new Date().toISOString() }, callback);
  }

  return null;
}
