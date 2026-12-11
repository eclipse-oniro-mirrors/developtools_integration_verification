import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct BreakpointPage {
  @State statusText: string = 'B 断点管理';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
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
            Button('单步调试测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 单步调试测试';
                try {
                  let ret = this.scenarios.scenarioStepping();
                  this.statusText = `单步调试测试: ${ret}`;
                } catch (e) {
                  this.statusText = `单步调试测试 error: ${e}`;
                }
              })
            Button('状态机测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 状态机测试';
                try {
                  let ret = this.scenarios.scenarioThreeStateMachine();
                  this.statusText = `状态机测试: ${ret}`;
                } catch (e) {
                  this.statusText = `状态机测试 error: ${e}`;
                }
              })
            Button('条件断点循环')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithCounter();
                  this.statusText = `条件断点循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点循环 error: ${e}`;
                }
              })
            Button('条件断点短循环')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点短循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithCounterShort();
                  this.statusText = `条件断点短循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点短循环 error: ${e}`;
                }
              })
            Button('条件断点算术循环')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点算术循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithArithmetic();
                  this.statusText = `条件断点算术循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点算术循环 error: ${e}`;
                }
              })
            Button('条件断点字符串循环')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点字符串循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithStringCondition();
                  this.statusText = `条件断点字符串循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点字符串循环 error: ${e}`;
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
