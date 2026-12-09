// Read state back from a deployed ParametricCoverPool
// (Studio Next, chain 61997).
// Usage: node verify.mjs <contractAddress> pool
//        node verify.mjs <contractAddress> policy <policyId>
//        node verify.mjs <contractAddress> underwriter <address>
import { createClient } from 'genlayer-js';
import { studioDevnet } from 'genlayer-js/chains';
import { http } from 'viem';

const [,, addr, kind, id] = process.argv;
if (!addr || !kind) {
  console.error('usage: node verify.mjs <contractAddress> pool|policy|underwriter [id]');
  process.exit(1);
}
const fn = kind === 'pool' ? 'get_pool'
  : kind === 'policy' ? 'get_policy' : 'get_underwriter';
const args = kind === 'pool' ? [] : [id];
const client = createClient({ chain: studioDevnet, transport: http(studioDevnet.rpcUrls.default.http[0]) });
const result = await client.readContract({ address: addr, functionName: fn, args });
console.log(`${fn}(${args.join(',')}) =>`, JSON.stringify(result, null, 2));
