import { hapTasks } from '@ohos/hvigor-ohos-plugin';
import * as fs from 'fs';
import * as path from 'path';

// 构建后输出的 hap 名字（hvigor 默认名为 module-target-signed.hap，无法在配置里指定）
const FINAL_HAP_NAME = 'hotreload_test.hap';
// true = 只保留 FINAL_HAP_NAME；false = 同时保留 hvigor 默认名（热重载 hqf 产物依赖默认名，建议 false）
const REMOVE_ORIGINAL = false;

function newest(dir: string, files: string[]): string | undefined {
    if (!files.length) {
        return undefined;
    }
    const sorted = files.slice().sort((a, b) => fs.statSync(path.join(dir, b)).mtimeMs - fs.statSync(path.join(dir, a)).mtimeMs);
    return path.join(dir, sorted[0]);
}

function pickHap(dir: string): string | undefined {
    if (!fs.existsSync(dir)) {
        return undefined;
    }
    const all = fs.readdirSync(dir).filter((f) => f.endsWith('.hap') && f !== FINAL_HAP_NAME);
    const signed = all.filter((f) => f.includes('signed') && !f.includes('unsigned'));
    return newest(dir, signed) ?? newest(dir, all);
}

function emitFinalHap(moduleDir: string): void {
    const outDir = path.join(moduleDir, 'build', 'default', 'outputs', 'default');
    const src = pickHap(outDir);
    if (!src) {
        console.log('[emitFinalHapName] no hap found, skip');
        return;
    }
    const dst = path.join(outDir, FINAL_HAP_NAME);
    if (fs.existsSync(dst)) {
        fs.unlinkSync(dst);
    }
    if (REMOVE_ORIGINAL) {
        fs.renameSync(src, dst);
    } else {
        fs.copyFileSync(src, dst);
    }
    console.log(`[emitFinalHapName] ${path.basename(src)} -> ${FINAL_HAP_NAME}`);
}

const emitFinalHapPlugin = {
    pluginId: 'emitFinalHapName',
    apply(node: { registerTask: (task: object) => void; getNodePath: () => string }) {
        node.registerTask({
            name: 'emitFinalHapName',
            postDependencies: ['assembleHap'],
            run() {
                emitFinalHap(node.getNodePath());
            }
        });
    }
};

export default {
    system: hapTasks,
    plugins: [emitFinalHapPlugin]
}
