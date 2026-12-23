/**
 * Salas do jogo pela internet. Só apresenta os dois jogadores: depois eles conversam direto, de aparelho para aparelho, e esta ligação fecha.
 * Se a rede deles não deixar a ligação direta, as mensagens passam por aqui mesmo. Nada é guardado.
 * Na Vercel cada pessoa pode cair numa cópia diferente do servidor: a apresentação então passa por um caderninho comum (`caderno`), que apaga sozinho.
 */
import { WebSocketServer } from "ws";
const LETRAS = /^[A-Z0-9]{4,6}$/, MAIOR = 60000, AFASTA = 700;
export function liga(servidor, { caminho = "/api/sala", caderno = null, eu = Math.random().toString(36).slice(2) } = {}) {
  /** código → [quem criou, quem entrou] */
  const salas = new Map(), wss = new WebSocketServer({ noServer: true, maxPayload: MAIOR });
  servidor.on("upgrade", (q, s, h) => { const u = new URL(q.url, "http://x"); if (!u.pathname.startsWith(caminho)) return; wss.handleUpgrade(q, s, h, (ws) => entra(ws, u.searchParams)); });
  const diz = (ws, o) => { if (ws.readyState === 1) ws.send(JSON.stringify(o)); };
  function entra(ws, P) {
    const c = String(P.get("c") ?? "").toUpperCase(), l = P.get("l") === "1" ? 1 : 0, id = String(P.get("i") ?? "").slice(0, 24); if (!LETRAS.test(c) || !id) { diz(ws, { t: "erro" }); ws.close(); return; }
    let S = salas.get(c); if (P.get("p") && S?.[1 - l]?.ws.readyState !== 1) { diz(ws, { t: "nada" }); ws.close(); return; } /* só procurando em qual cópia o amigo está */ if (!S) salas.set(c, (S = [null, null])); const velho = S[l]; if (velho && velho.id !== id && velho.ws.readyState === 1) { diz(ws, { t: "cheia" }); ws.close(); return; }
    const E = { ws, id, vivo: true, sinais: [], n: 0, lidos: 0, dele: "", longe: false, relogio: null }; S[l] = E; if (velho) { velho.trocado = true; try { velho.ws.close(); } catch { /* já tinha caído */ } }
    const outro = () => { const o = S[1 - l]; return o && o.ws.readyState === 1 ? o : null; }, chave = (q) => `tenis:${c}:${q}`;
    diz(ws, { t: "oi", juntos: !!outro() }); if (outro()) { diz(outro().ws, { t: "chegou" }); outro().longe = false; }
    const anota = async () => { if (caderno) try { await caderno.set(chave(l), { id, eu, q: Date.now(), n: E.n, s: E.sinais }, { ttl: 90 }); } catch { /* sem caderno: segue só com quem está nesta cópia */ } };
    const nasceu = Date.now(); let volta = 0, giro = 0, ocupado = false; const olha = async () => { // enquanto o outro não está nesta cópia do servidor, procura no caderno
      if (ocupado || !caderno || outro() || (Date.now() - nasceu > 60000 && giro++ % 3)) return; ocupado = true; /* esperando há mais de um minuto: olha com menos frequência */ try {
        if (Date.now() - volta > 9000) { volta = Date.now(); await anota(); } const r = await caderno.get(chave(1 - l)); if (r && r.eu !== eu && Date.now() - r.q < 25000) { if (r.id !== E.dele) { E.dele = r.id; E.lidos = 0; E.longe = true; diz(ws, { t: "chegou", longe: true }); } const novos = r.n - E.lidos; if (novos > 0) { for (const m of r.s.slice(-novos)) if (ws.readyState === 1) ws.send(m); E.lidos = r.n; } }
      } catch { /* tenta de novo já já */ } ocupado = false; };
    E.relogio = setInterval(olha, AFASTA); void olha();
    ws.on("message", (d, bin) => { E.vivo = true; if (bin) return; const m = d.toString(); if (m === "p") { ws.send("p"); return; } const o = outro(); if (o) { o.ws.send(m); return; } if (m.startsWith('{"t":"s"') && E.sinais.push(m)) { E.n++; if (E.sinais.length > 40) E.sinais.shift(); void anota(); } });
    const sai = () => { clearInterval(E.relogio); if (S[l] === E) { S[l] = null; if (outro()) diz(outro().ws, { t: "saiu" }); if (!S[0] && !S[1]) salas.delete(c); } }; ws.on("close", sai); ws.on("error", sai);
  }
  return { salas, wss };
}
