/**
 * DebugWorker.ets — H Worker 内调试目标脚本
 */
import { ThreadWorkerGlobalScope, MessageEvents, worker } from '@kit.ArkTS';

const workerPort: ThreadWorkerGlobalScope = worker.workerPort;

function workerCompute(n: number): number {
  let acc: number = 0;
  for (let i: number = 0; i < n; i++) {
    acc = acc + i; // @breakpoint H01
  }
  return acc;
}

workerPort.onmessage = (e: MessageEvents): void => {
  let data: number = e.data as number;
  let result: number = workerCompute(data);
  workerPort.postMessage(result);
};
