import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';

const [action, cwd] = process.argv.slice(2);
if (action !== 'list' && action !== 'status') throw new Error('Unsupported MCP operation.');

const client = new Client({ name: 'aum-desk', version: '0.1.0' });
const transport = new StdioClientTransport({
  command: process.execPath,
  args: [fileURLToPath(new URL('./dist/index.js', import.meta.url))],
  env: { ...process.env },
  cwd,
});

try {
  await client.connect(transport, { timeout: 15_000 });
  const result = action === 'list'
    ? await client.listTools(undefined, { timeout: 15_000 })
    : await client.callTool(
      { name: 'aum_status', arguments: { cwd } }, undefined, { timeout: 35_000 },
    );
  process.stdout.write(JSON.stringify(result));
} finally {
  await client.close();
}
