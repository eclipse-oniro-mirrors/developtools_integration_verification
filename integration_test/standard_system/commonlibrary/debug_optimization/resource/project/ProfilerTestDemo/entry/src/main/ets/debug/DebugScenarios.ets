/**
 * DebugScenarios.ets
 * 测试调试调优的各场景函数,每个场景对应一个可被断点/异常/采样捕获的函数
 *
 * ==================== 断点位置参考表 ====================
 * 标记 // @breakpoint 的行为推荐断点设置位置
 * CDP setBreakpointByUrl 的 line_number 为 0-based (从0开始计数)
 * 生成 demo 时必须在每个场景函数体内标注 @breakpoint 并更新此表
 *
 * 函数                        | 0-based | 用途                  | 测试用例
 * scenarioBreakpointTest      |    35   | 断点命中              | TestDebuggerFlowVerify
 * scenarioThreeStateMachine   |    47   | 符号断点/会话管理     | TestSessionEnableDisable, run_test.py
 * scenarioStepping            |    60   | 单步调试入口          | TestBreakpointHitVerify, TestStepIntoVerify
 * funcA                       |    66   | stepInto目标          | TestBreakpointHitVerify, TestStepIntoVerify
 * funcB                       |   N/A   | stepOver验证          | TestStepIntoVerify (无可设断点行,通过stepOver验证)
 * testLocalScope              |    86   | 表达式求值            | TestEvaluateVerify
 * scenarioPauseOnExceptions   |    96   | 异常暂停              | TestPauseOnExceptions, TestExceptionStackVerify
 * scenarioUncaughtException   |   110   | 未捕获异常            |
 * scenarioProfilerTest        |   120   | CPU Profiler采样      |
 * scenarioHeapAllocTest       |   131   | HeapProfiler内存分配  |
 * scenarioReloadTest          |   143   | 热重载值测试          |
 * scenarioDeepCallStack       |   N/A   | 深调用栈异常          | (无可设断点行,通过异常暂停验证)
 * ====================================================================
 */

export class DebugScenarios {
    private counter: number = 0;

    /**
     * 场景1: 断点命中测试
     * 设置断点后点击触发,验证paused事件的callFrames
     */
    scenarioBreakpointTest(): number {
        let a: number = 10;
        let b: number = 20;
        let result: number = a + b; // @breakpoint
        this.counter++;
        return result;
    }

    /**
     * 场景2: 状态机测试 (symbolic breakpoint target)
     * run_test.py --quick 使用此函数名设置符号断点
     */
    scenarioThreeStateMachine(): string {
        let state: number = 0;
        for (let i = 0; i < 3; i++) {
            state = (state + 1) % 3; // @breakpoint
        }
        return `state-${state}`;
    }

    /**
     * 场景3: 单步调试测试 (scenarioStepping → funcA → funcB)
     * stepInto: scenarioStepping → funcA
     * stepOver: funcA 内跳过 funcB 内部
     * stepOut: funcA → scenarioStepping
     */
    scenarioStepping(): number {
        let x: number = 1;
        let y: number = this.funcA(x); // @breakpoint
        return x + y;
    }

    funcA(val: number): number {
        let a: number = val + 1;
        let b: number = this.funcB(a); // @breakpoint
        return a + b;
    }

    funcB(val: number): number {
        let c: number = val * 2;
        return c; // no valid breakpoint line in funcB
    }

    /**
     * 场景4: 表达式求值测试
     * 断点设在函数体内,验证 evaluateOnCallFrame 读取局部变量
     * localVar=10, localConst="hello", a=3, b=7
     */
    testLocalScope(): number {
        let localVar: number = 10;
        const localConst: string = 'hello';
        let a: number = 3;
        let b: number = 7;
        let result: number = a + b + localVar;
        return result; // @breakpoint
    }

    /**
     * 场景5: 异常暂停测试
     * setPauseOnExceptions("all")后,throw会触发exception pause
     */
    scenarioPauseOnExceptions(): void {
        let caught: boolean = false;
        try {
            throw new Error('test exception for pause on exceptions'); // @breakpoint
        } catch (e) {
            caught = true;
        }
        if (!caught) {
            throw new Error('exception was not caught');
        }
    }

    /**
     * 场景6: 未捕获异常测试
     * 直接抛出异常不捕获,验证uncaught exception pause
     */
    scenarioUncaughtException(): void {
        throw new Error('uncaught test exception'); // @breakpoint
    }

    /**
     * 场景7: CPU Profiler采样测试
     * 做足够多的计算让Profiler能采样到
     */
    scenarioProfilerTest(): number {
        let total: number = 0;
        for (let i = 0; i < 100000; i++) {
            total += i * 2; // @breakpoint
        }
        return total;
    }

    /**
     * 场景8: HeapProfiler内存分配测试
     */
    scenarioHeapAllocTest(): number[] {
        let arr: number[] = [];
        for (let i = 0; i < 10000; i++) {
            arr.push(i); // @breakpoint
        }
        return arr;
    }

    /**
     * 场景9: 热重载可变值
     * 此变量的值可通过HQF补丁修改,用于验证热/冷重载
     */
    public static reloadValue: string = 'before-reload';

    scenarioReloadTest(): string {
        return DebugScenarios.reloadValue; // @breakpoint
    }

    /**
     * 场景10: 深调用栈测试
     * 用于验证异常回栈中的callFrames深度
     */
    scenarioDeepCallStack(depth: number = 5): number {
        if (depth <= 0) {
            throw new Error('deep call stack exception'); // no valid breakpoint line
        }
        return this.scenarioDeepCallStack(depth - 1) + 1;
    }
}
