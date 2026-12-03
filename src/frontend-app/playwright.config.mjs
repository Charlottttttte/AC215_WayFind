import {defineConfig, devices} from '@playwright/test';
import {fileURLToPath} from 'node:url';

const root = fileURLToPath(new URL('.', import.meta.url));
const liveURL = process.env.E2E_APP_URL;
const python = process.env.WAYFIND_E2E_PYTHON || '../api-service/.venv/bin/python';
if (process.argv.some(x => x.includes('live-chromium')) && !liveURL) {
  throw new Error('Set E2E_APP_URL to the running local frontend for the real-model demo.');
}
export default defineConfig({
  testDir:'./tests/e2e', fullyParallel:false, workers:1, retries:0,
  timeout:30000, expect:{timeout:10000},
  reporter:[['list'], ['html',{open:'never'}], ['junit',{outputFile:'test-results/e2e-results.xml'}]],
  use:{...devices['Desktop Chrome'], baseURL:liveURL || 'http://127.0.0.1:18080',
    trace:'retain-on-failure', screenshot:'only-on-failure'},
  webServer:liveURL ? undefined : [
    {command:`${python} tests/e2e/serve_api.py`, cwd:root, url:'http://127.0.0.1:18765/api/status',
      timeout:60000, reuseExistingServer:false},
    {command:`${python} server.py`, cwd:root, url:'http://127.0.0.1:18080/health',
      env:{HOST:'127.0.0.1',PORT:'18080',SEARCH_API_URL:'http://127.0.0.1:18765/api/search'},
      timeout:30000,reuseExistingServer:false},
  ],
  projects:[
    {name:'fixture-chromium',testMatch:'journey.spec.mjs'},
    {name:'live-chromium',testMatch:'live.spec.mjs',use:{video:'on',trace:'on',
      viewport:{width:1440,height:1000},launchOptions:process.env.RECORD_DEMO==='1' ? {slowMo:180} : {}}},
  ],
});
