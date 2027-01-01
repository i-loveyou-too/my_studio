// 냥's 작업실 PM2 설정. 이름은 nyang-studio* 만 써요 (냥핸드·AIMON 앱과 겹치지 않게).
// NYANG_AGENT_MODE=separate 일 때만 피클 연결을 8788의 별도 프로세스로 띄워요 (메모리 약 50MB 더 씀).
const base = process.env.NYANG_BASE || '/home/clover/nyang-studio';
const common = {
  cwd: base, interpreter: 'bash', autorestart: true, max_restarts: 10, min_uptime: '20s', restart_delay: 5000,
  kill_timeout: 5000, merge_logs: true, time: true, env: { NYANG_BASE: base },
};
const apps = [{
  ...common, name: 'nyang-studio', script: `${base}/current/deploy/lite/run.sh`, args: 'api',
  max_memory_restart: '200M', out_file: `${base}/logs/api.out.log`, error_file: `${base}/logs/api.err.log`,
}];
if (process.env.NYANG_AGENT_MODE === 'separate') {
  apps.push({
    ...common, name: 'nyang-studio-agent', script: `${base}/current/deploy/lite/run.sh`, args: 'agent',
    max_memory_restart: '120M', out_file: `${base}/logs/agent.out.log`, error_file: `${base}/logs/agent.err.log`,
  });
}
module.exports = { apps };
