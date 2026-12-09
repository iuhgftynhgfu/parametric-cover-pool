// Build an addTransaction payload that CALLS a PAYABLE method on a
// deployed intelligent contract, attaching GEN value (Studio Next,
// chain 61997). tx value = userValue + feeValue, matching genlayer-js
// writeContract composition.
// Usage: node build_call_value.mjs <senderAddress> <contractAddress> <functionName> <jsonArgsArray> <valueWei>
// Prints a ---TX--- JSON block: {to, data, value, ...} for sign_broadcast.py.
import { createClient, abi } from 'genlayer-js';
import { studioDevnet } from 'genlayer-js/chains';
import { http, encodeFunctionData } from 'viem';

const CONSENSUS = studioDevnet.consensusMainContract.address;
const [,, sender, address, functionName, argsJson, valueWei] = process.argv;
if (!sender || !address || !functionName || argsJson === undefined || valueWei === undefined) {
  console.error('usage: node build_call_value.mjs <sender> <contract> <function> <jsonArgs> <valueWei>');
  process.exit(1);
}
const callArgs = JSON.parse(argsJson);
const userValue = BigInt(valueWei);
const client = createClient({ chain: studioDevnet, transport: http(studioDevnet.rpcUrls.default.http[0]) });

async function main() {
  const fees = await client.estimateTransactionFees({});
  const calldataObj = abi.calldata.makeCalldataObject(functionName, callArgs, undefined);
  const methodCalldata = abi.calldata.encode(calldataObj);
  const serializedData = abi.transactions.serialize([methodCalldata, false]);
  const validUntil = BigInt(Math.floor(Date.now() / 1000) + 3600);
  const params = {
    sender,
    recipient: address,
    numOfInitialValidators: BigInt(studioDevnet.defaultNumberOfInitialValidators),
    maxRotations: BigInt(studioDevnet.defaultConsensusMaxRotations),
    validUntil,
    saltNonce: 0n,
    userValue,
    feesDistribution: fees.distribution,
    txCalldata: serializedData,
    messageAllocations: fees.messageAllocations ?? [],
  };
  const data = encodeFunctionData({
    abi: studioDevnet.consensusMainContract.abi,
    functionName: 'addTransaction',
    args: [params],
  });
  const value = fees.feeValue + userValue;
  console.log('---TX---');
  console.log(JSON.stringify({ to: CONSENSUS, data, value: value.toString(), valueGen: (Number(value) / 1e18).toFixed(6), userValue: userValue.toString(), feeValue: fees.feeValue.toString(), validUntil: validUntil.toString(), fn: functionName, args: callArgs }));
}
main().catch(e => { console.error('BUILD FAIL:', e.message); process.exit(1); });
