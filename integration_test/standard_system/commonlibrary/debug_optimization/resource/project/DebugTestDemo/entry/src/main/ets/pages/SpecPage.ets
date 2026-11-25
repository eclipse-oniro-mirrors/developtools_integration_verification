import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct SpecPage {
  @State statusText: string = 'O ArkTS Spec';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('块级遮蔽')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 块级遮蔽';
                try {
                  let ret = this.scenarios.scenarioBlockShadow();
                  this.statusText = `块级遮蔽: ${ret}`;
                } catch (e) {
                  this.statusText = `块级遮蔽 error: ${e}`;
                }
              })
            Button('if-else分支')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running if-else分支';
                try {
                  let ret = this.scenarios.scenarioIfElse(true);
                  this.statusText = `if-else分支: ${ret}`;
                } catch (e) {
                  this.statusText = `if-else分支 error: ${e}`;
                }
              })
            Button('if-else假分支')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running if-else假分支';
                try {
                  let ret = this.scenarios.scenarioIfElse(false);
                  this.statusText = `if-else假分支: ${ret}`;
                } catch (e) {
                  this.statusText = `if-else假分支 error: ${e}`;
                }
              })
            Button('for-of迭代')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running for-of迭代';
                try {
                  let ret = this.scenarios.scenarioForOf();
                  this.statusText = `for-of迭代: ${ret}`;
                } catch (e) {
                  this.statusText = `for-of迭代 error: ${e}`;
                }
              })
            Button('try-finally')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running try-finally';
                try {
                  let ret = this.scenarios.scenarioTryFinally();
                  this.statusText = `try-finally: ${ret}`;
                } catch (e) {
                  this.statusText = `try-finally error: ${e}`;
                }
              })
            Button('枚举值')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 枚举值';
                try {
                  let ret = this.scenarios.scenarioEnumUse();
                  this.statusText = `枚举值: ${ret}`;
                } catch (e) {
                  this.statusText = `枚举值 error: ${e}`;
                }
              })
            Button('虚分派')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 虚分派';
                try {
                  let ret = this.scenarios.scenarioOverrideDispatch();
                  this.statusText = `虚分派: ${ret}`;
                } catch (e) {
                  this.statusText = `虚分派 error: ${e}`;
                }
              })
            Button('重载值测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 重载值测试';
                try {
                  let ret = this.scenarios.scenarioReloadTest();
                  this.statusText = `重载值测试: ${ret}`;
                } catch (e) {
                  this.statusText = `重载值测试 error: ${e}`;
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
