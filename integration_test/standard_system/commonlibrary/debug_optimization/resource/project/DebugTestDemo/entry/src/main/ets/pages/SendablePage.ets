import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct SendablePage {
  @State statusText: string = 'I Sendable';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('Sendable递增')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Sendable递增';
                try {
                  let ret = this.scenarios.scenarioSendable();
                  this.statusText = `Sendable递增: ${ret}`;
                } catch (e) {
                  this.statusText = `Sendable递增 error: ${e}`;
                }
              })
            Button('Sendable本地')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Sendable本地';
                try {
                  let ret = this.scenarios.scenarioSendableLocal();
                  this.statusText = `Sendable本地: ${ret}`;
                } catch (e) {
                  this.statusText = `Sendable本地 error: ${e}`;
                }
              })
            Button('Sendable混合')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Sendable混合';
                try {
                  let ret = this.scenarios.scenarioSendableMixed();
                  this.statusText = `Sendable混合: ${ret}`;
                } catch (e) {
                  this.statusText = `Sendable混合 error: ${e}`;
                }
              })
            Button('SendablePromise')
              .width('92%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running SendablePromise';
                try {
                  let ret = await this.scenarios.scenarioSendablePromise();
                  this.statusText = `SendablePromise: ${ret}`;
                } catch (e) {
                  this.statusText = `SendablePromise error: ${e}`;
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
