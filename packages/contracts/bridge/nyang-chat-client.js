/* 냥's 작업실 — chat client for the Studio screen (plain script, no build step).
 *
 * The rules this file enforces for the screen:
 *  - Model-cost requests go through act(event, …) only. It refuses unless the DOM event is a
 *    real user click/Enter (event.isTrusted), and gives each one a fresh X-Nyang-User-Action id.
 *    A retry after a network error reuses the same id, so the server runs it once.
 *  - Every write also sends X-Nyang-CSRF from the paired session (live workspace).
 *  - Nothing here runs on a timer. stream() only listens (SSE), it never sends.
 *
 * Usage (page served by the Studio server itself, so the session cookie is same-origin):
 *   const api = NyangChat.create({ workspace: 'live' });
 *   await api.ready();                       // pairs from #pair=CODE if present, then loads CSRF
 *   button.onclick = (ev) => api.act(ev, 'POST', `/conversations/${id}/messages`, { text });
 */
(function (root) {
  'use strict';
  // Routes that need X-Nyang-User-Action (a real click). Same list as openapi.json headers.
  var ACTION_ROUTES = [
    ['POST', /^\/conversations\/[^/]+\/(messages|steer|interrupt|approvals|relay\/check|relay\/tasks|worktree|agent-tasks)$/],
    ['DELETE', /^\/conversations\/[^/]+$/],
    ['POST', /^\/meetings\/[^/]+\/(messages|relay)$/],
    ['POST', /^\/handoffs\/[^/]+\/send$/],
    ['POST', /^\/imports(\/manual)?$/],
    ['POST', /^\/worktrees\/[^/]+\/(diff|remove)$/],
    ['PATCH', /^\/settings(\/model-calls)?$/],
    ['POST', /^\/settings\/(backup|emergency-stop)$/],
    ['PUT', /^\/settings\/secrets\/[^/]+$/], ['DELETE', /^\/settings\/secrets\/[^/]+$/],
    ['POST', /^\/relay\/crosswalk\/friends\/[^/]+\/status$/],
    ['POST', /^\/agent-link\/tokens$/], ['DELETE', /^\/agent-link\/tokens\/[^/]+$/]
  ];
  function isAction(method, path) {
    var p = path.split('?')[0];
    return ACTION_ROUTES.some(function (r) { return r[0] === method && r[1].test(p); });
  }

  function newId() {
    if (root.crypto && root.crypto.randomUUID) return 'act-' + root.crypto.randomUUID();
    return 'act-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
  }

  // The folder the page was served from: /nyangstudio/index.html -> /nyangstudio, / -> ''.
  // So the same files work at a host's root or under a path such as https://aimon.teamzsoft.com/nyangstudio/.
  function pageBase() {
    var p = (root.location && root.location.pathname) || '/';
    return p.slice(0, p.lastIndexOf('/'));
  }

  function create(opts) {
    opts = opts || {};
    var base = (opts.base != null ? opts.base : pageBase()) + '/api/v1';
    var ws = opts.workspace || 'live';
    var f = opts.fetch || root.fetch.bind(root);
    var csrf = null;

    function url(path) { return base + path + (path.indexOf('?') >= 0 ? '&' : '?') + 'workspace=' + ws; }

    async function call(method, path, body, extra) {
      var h = Object.assign({ 'Content-Type': 'application/json' }, extra || {});
      if (method !== 'GET' && csrf) h['X-Nyang-CSRF'] = csrf;
      var r = await f(url(path), { method: method, headers: h, credentials: 'same-origin',
                                   body: body === undefined ? undefined : JSON.stringify(body) });
      var data = null;
      try { data = await r.json(); } catch (e) { data = null; }
      if (!r.ok) {
        var err = new Error((data && data.error && data.error.message) || ('HTTP ' + r.status));
        err.status = r.status; err.code = data && data.error && data.error.code;
        throw err;
      }
      return data;
    }

    async function ready() {
      if (ws !== 'live') return { paired: true, required: false };
      var hash = (root.location && root.location.hash) || '';
      var m = hash.match(/pair=([A-Za-z0-9-]{6,20})/);
      if (m) {
        var p = await call('POST', '/auth/pair', { code: m[1], label: opts.label || 'browser' });
        csrf = p.csrf;
        if (root.history && root.history.replaceState) root.history.replaceState(null, '', root.location.pathname);
        return p;
      }
      var s = await call('GET', '/auth/session');
      csrf = s.csrf;
      return s;
    }

    /* A user action. ev must be the click/keydown event the user made. */
    async function act(ev, method, path, body, options) {
      options = options || {};
      if (!options.allowUntrusted && !(ev && ev.isTrusted === true)) {
        throw new Error('act() needs the real click/Enter event (no automatic model calls)');
      }
      var id = newId();
      var tries = options.retries == null ? 2 : options.retries;
      for (var i = 0; ; i++) {
        try {
          return await call(method, path, body, { 'X-Nyang-User-Action': id });
        } catch (e) {
          if (e.status || i >= tries) throw e;  // only network errors are retried, with the same id
        }
      }
    }

    function write(method, path, body) {
      if (isAction(method, path)) throw new Error('this route is a user action: use act(event, …)');
      return call(method, path, body);
    }

    function read(path) { return call('GET', path); }

    function stream(convId, afterSeq, onMessage, onStatus) {
      var es = new root.EventSource(url('/conversations/' + convId + '/stream') + '&after_seq=' + (afterSeq || 0));
      es.addEventListener('message', function (e) { onMessage(JSON.parse(e.data)); });
      es.addEventListener('status', function (e) { if (onStatus) onStatus(JSON.parse(e.data).status); });
      es.addEventListener('deleted', function () { es.close(); });
      return function close() { es.close(); };
    }

    return { ready: ready, act: act, write: write, read: read, stream: stream, newId: newId, isAction: isAction,
             get csrf() { return csrf; } };
  }

  var api = { create: create, pageBase: pageBase };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.NyangChat = api;
})(typeof window !== 'undefined' ? window : globalThis);
