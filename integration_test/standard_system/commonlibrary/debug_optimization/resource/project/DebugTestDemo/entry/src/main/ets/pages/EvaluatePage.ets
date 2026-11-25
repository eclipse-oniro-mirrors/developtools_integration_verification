import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct EvaluatePage {
  @State statusText: string = 'E 表达式求值';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('表达式求值测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式求值测试';
                try {
                  let ret = this.scenarios.testLocalScope();
                  this.statusText = `表达式求值测试: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式求值测试 error: ${e}`;
                }
              })
            Button('表达式丰富类型')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式丰富类型';
                try {
                  let ret = this.scenarios.scenarioEvaluateRich();
                  this.statusText = `表达式丰富类型: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式丰富类型 error: ${e}`;
                }
              })
            Button('表达式闭包')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式闭包';
                try {
                  let ret = this.scenarios.scenarioEvaluateClosure();
                  this.statusText = `表达式闭包: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式闭包 error: ${e}`;
                }
              })
            Button('表达式解构')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式解构';
                try {
                  let ret = this.scenarios.scenarioEvaluateDestruct();
                  this.statusText = `表达式解构: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式解构 error: ${e}`;
                }
              })
            Button('表达式this')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式this';
                try {
                  let ret = this.scenarios.scenarioEvaluateThis();
                  this.statusText = `表达式this: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式this error: ${e}`;
                }
              })
            Button('表达式类型联合')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式类型联合';
                try {
                  let ret = this.scenarios.scenarioEvaluateTypes();
                  this.statusText = `表达式类型联合: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式类型联合 error: ${e}`;
                }
              })
            Button('表达式类Spec')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式类Spec';
                try {
                  let ret = this.scenarios.scenarioEvaluateClass();
                  this.statusText = `表达式类Spec: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式类Spec error: ${e}`;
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
