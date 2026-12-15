import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
import {extname} from "node:path";

const mime = {".html":"text/html",".css":"text/css",".js":"text/javascript",".png":"image/png",".jpg":"image/jpeg"};
createServer(async (req, res) => {
  const path = new URL(req.url, "http://localhost").pathname;
  if (!path.startsWith("/PenguinFactory/")) return res.writeHead(404).end();
  const file = path.slice("/PenguinFactory".length) + (path.endsWith("/") ? "index.html" : "");
  try {
    const data = await readFile("dist-pages" + file);
    res.writeHead(200, {"Content-Type": mime[extname(file)] || "application/octet-stream"}).end(data);
  } catch { res.writeHead(404).end(); }
}).listen(4197,"127.0.0.1");
