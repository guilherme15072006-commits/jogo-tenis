/** Porta de entrada na Vercel: as salas do jogo com amigo. */
import http from "node:http";
import { getCache } from "@vercel/functions";
import { liga } from "../lib/sala.js";
const casa = http.createServer((q, r) => { r.writeHead(426, { "content-type": "text/plain; charset=utf-8" }).end("Aqui funcionam as salas do jogo de tênis."); });
liga(casa, { caderno: { get: (k) => getCache({ namespace: "tenis" }).get(k), set: (k, v, o) => getCache({ namespace: "tenis" }).set(k, v, o) } });
export default casa;
