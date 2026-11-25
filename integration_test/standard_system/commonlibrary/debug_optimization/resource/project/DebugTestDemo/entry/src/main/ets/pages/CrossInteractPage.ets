import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct CrossInteractPage {
  @State statusText: string = 'M Debugger×Profiler';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('CPU Profiler')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running CPU Profiler';
                try {
                  let ret = this.scenarios.scenarioProfilerTest();
                  this.statusText = `CPU Profiler: ${ret}`;
                } catch (e) {
                  this.statusText = `CPU Profiler error: ${e}`;
                }
              })
            Button('Heap Alloc')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Heap Alloc';
                try {
                  let ret = this.scenarios.scenarioHeapAllocTest();
                  this.statusText = `Heap Alloc: ${ret}`;
                } catch (e) {
                  this.statusText = `Heap Alloc error: ${e}`;
                }
              })
            Button('断点测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 断点测试';
                try {
                  let ret = this.scenarios.scenarioBreakpointTest();
                  this.statusText = `断点测试: ${ret}`;
                } catch (e) {
                  this.statusText = `断点测试 error: ${e}`;
                }
              })
        }
        .width('100%')
      }
      .layoutWeight(1)
    }
    .width('100%')
    .height('100%')
  }
}
