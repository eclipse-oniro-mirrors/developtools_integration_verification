import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct Index {
    @State message: string = 'DebugTestDemo';
    @State resultText: string = '';
    private scenarios: DebugScenarios = new DebugScenarios();

    build() {
        Column({ space: 20 }) {
            Text(this.message)
                .fontSize(24)
                .fontWeight(FontWeight.Bold)
                .margin({ top: 30 })

            Text(this.resultText)
                .fontSize(16)
                .fontColor(Color.Gray)
                .minFontScale(1)
                .maxFontScale(2)

            Button('断点测试')
                .width('80%')
                .onClick(() => {
                    let result = this.scenarios.scenarioBreakpointTest();
                    this.resultText = `breakpoint result: ${result}`;
                })

            Button('状态机测试')
                .width('80%')
                .onClick(() => {
                    let result = this.scenarios.scenarioThreeStateMachine();
                    this.resultText = `state machine: ${result}`;
                })

            Button('单步调试测试')
                .width('80%')
                .onClick(() => {
                    let result = this.scenarios.scenarioStepping();
                    this.resultText = `stepping result: ${result}`;
                })

            Button('表达式求值测试')
                .width('80%')
                .onClick(() => {
                    let result = this.scenarios.testLocalScope();
                    this.resultText = `localScope result: ${result}`;
                })

            Button('CPU Profiler')
                .width('80%')
                .onClick(() => {
                    let result = this.scenarios.scenarioProfilerTest();
                    this.resultText = `profiler total: ${result}`;
                })

            Button('Heap Alloc')
                .width('80%')
                .onClick(() => {
                    let arr = this.scenarios.scenarioHeapAllocTest();
                    this.resultText = `heap alloc size: ${arr.length}`;
                })

            Button('异常暂停测试')
                .width('80%')
                .onClick(() => {
                    this.scenarios.scenarioPauseOnExceptions();
                    this.resultText = 'exception scenario done';
                })

            Button('未捕获异常')
                .width('80%')
                .onClick(() => {
                    this.scenarios.scenarioUncaughtException();
                })

            Button('深调用栈异常')
                .width('80%')
                .onClick(() => {
                    try {
                        this.scenarios.scenarioDeepCallStack(5);
                    } catch (e) {
                        this.resultText = `deep stack exception: ${e}`;
                    }
                })

            Button('重载值测试')
                .width('80%')
                .onClick(() => {
                    this.resultText = `reloadValue: ${DebugScenarios.reloadValue}`;
                })
        }
        .width('100%')
        .height('100%')
        .justifyContent(FlexAlign.Center)
    }
}
