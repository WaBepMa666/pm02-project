// Выполняется в GitHub Actions. Берёт из data/pending записи, время которых наступило,
// и делает коммиты в README с проставленной датой (GIT_AUTHOR_DATE = выбранное время).
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process');
const [repo, data] = process.argv.slice(2);
const git = (cwd, args, env = {}) =>
  execFileSync('git', args, { cwd, env: { ...process.env, ...env }, stdio: ['ignore', 'pipe', 'inherit'] }).toString();
const cfg = JSON.parse(fs.readFileSync(path.join(data, 'config.json'), 'utf8'));
const pend = path.join(data, 'pending'), done = path.join(data, 'done');
if (!fs.existsSync(pend)) { console.log('no pending'); process.exit(0); }
const due = fs.readdirSync(pend).filter(f => f.endsWith('.json'))
  .map(f => ({ f, e: JSON.parse(fs.readFileSync(path.join(pend, f), 'utf8')) }))
  .filter(x => Date.parse(x.e.when) <= Date.now())
  .sort((a, b) => Date.parse(a.e.when) - Date.parse(b.e.when));
if (!due.length) { console.log('nothing due'); process.exit(0); }
fs.mkdirSync(done, { recursive: true });
const rp = path.join(repo, 'README.md');
for (const { f, e } of due) {
  let t = fs.existsSync(rp) ? fs.readFileSync(rp, 'utf8') : '';
  if (t && !t.endsWith('\n')) t += '\n';
  fs.writeFileSync(rp, `${t}\n## ${e.title}\n\n${e.text || ''}\n`);
  git(repo, ['add', 'README.md']);
  git(repo, ['commit', '-m', e.title], {
    GIT_AUTHOR_NAME: cfg.name, GIT_AUTHOR_EMAIL: cfg.email,
    GIT_COMMITTER_NAME: cfg.name, GIT_COMMITTER_EMAIL: cfg.email,
    GIT_AUTHOR_DATE: e.when, GIT_COMMITTER_DATE: e.when,
  });
  fs.renameSync(path.join(pend, f), path.join(done, f));
}
git(data, ['add', '-A']);
git(data, ['-c', 'user.name=scheduler', '-c', 'user.email=scheduler@users.noreply.github.com', 'commit', '-m', 'done']);
if (process.env.NO_PUSH) process.exit(0);
const push = (d, br) => {
  for (let i = 0; i < 4; i++) {
    try { git(d, ['push', 'origin', 'HEAD:' + br]); return; }
    catch { git(d, ['-c', 'user.name=scheduler', '-c', 'user.email=s@x.y', 'pull', '--rebase', 'origin', br]); }
  }
  throw new Error('push failed: ' + br);
};
push(repo, git(repo, ['rev-parse', '--abbrev-ref', 'HEAD']).trim());
push(data, 'schedule-data');
