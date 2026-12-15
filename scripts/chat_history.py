"""Retain only conversation records in the owner's quota-backed workspace."""

PREPARE = r"""
const fs = require('node:fs');
const path = require('node:path');
const home = path.join(process.env.HOME, '.codex');
const store = '/workspace/.sandbox-console/chats';
fs.mkdirSync(home, {recursive:true,mode:0o700});
fs.mkdirSync(store, {recursive:true,mode:0o700});
for (const name of ['sessions', 'archived_sessions']) {
  const source = path.join(home, name);
  const target = path.join(store, name);
  fs.mkdirSync(target, {recursive:true,mode:0o700});
  if (fs.existsSync(source) && !fs.lstatSync(source).isSymbolicLink()) {
    fs.cpSync(source, target, {recursive:true});
    fs.rmSync(source, {recursive:true});
  }
  if (!fs.existsSync(source)) fs.symlinkSync(target, source);
}
const index = path.join(home, 'session_index.jsonl');
const savedIndex = path.join(store, 'session_index.jsonl');
if (!fs.existsSync(savedIndex)) fs.writeFileSync(savedIndex, '', {mode:0o600,flag:'wx'});
if (fs.existsSync(index) && !fs.lstatSync(index).isSymbolicLink()) {
  fs.appendFileSync(savedIndex, fs.readFileSync(index));
  fs.unlinkSync(index);
}
if (!fs.existsSync(index)) fs.symlinkSync(savedIndex, index);
"""


def prepare(worker, sid):
    worker.docker('exec', worker.names(sid)['agent'], 'node', '-e', PREPARE)
