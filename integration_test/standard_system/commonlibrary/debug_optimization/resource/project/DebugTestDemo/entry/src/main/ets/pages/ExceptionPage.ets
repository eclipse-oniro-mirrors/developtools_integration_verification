import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct ExceptionPage {
  @State statusText: string = 'F 异常与暂停';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('异常暂停测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 异常暂停测试';
                try {
                  let ret = this.scenarios.scenarioPauseOnExceptions();
                  this.statusText = `异常暂停测试: ${ret}`;
                } catch (e) {
                  this.statusText = `异常暂停测试 error: ${e}`;
                }
              })
            Button('未捕获异常')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 未捕获异常';
                this.scenarios.scenarioUncaughtException();
              })
            Button('深调用栈异常')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 深调用栈异常';
                try {
                  let ret = this.scenarios.scenarioDeepCallStack(5);
                  this.statusText = `深调用栈异常: ${ret}`;
                } catch (e) {
                  this.statusText = `深调用栈异常 error: ${e}`;
                }
              })
            Button('嵌套try-catch')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 嵌套try-catch';
                try {
                  let ret = this.scenarios.scenarioNestedTryCatch();
                  this.statusText = `嵌套try-catch: ${ret}`;
                } catch (e) {
                  this.statusText = `嵌套try-catch error: ${e}`;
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
