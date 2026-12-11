/**
 * UiProbe.ets —— 「页面UI与状态」维度 D01–D10 的被测组件，一点一个小卡。
 *
 * 页面把这些卡渲染在对应测试点的行下面（不是页面顶部一大块），组件在 aboutToAppear /
 * @Watch 回调里把自己当前的渲染态写进 ProbeStore，面板行读的就是这份快照。
 * 补丁改的也是这里的真实声明（@State 初值、文本源、fontSize、prop/link/provide 值）。
 */
import { ProbeStore } from './ProbeStore';

@Extend(Text)
function d03Size(size: number) {
  .fontSize(size)
}

@Component
export struct D01Card {
  @State count: number = 0; // D01

  aboutToAppear(): void {
    ProbeStore.set('D01', '状态 count=' + this.count);
  }

  build() {
    Text('被测 @State count=' + this.count)
      .fontSize(11)
      .fontColor('#6B6B6B')
      .id('probe_d01')
      .width('100%')
      .padding({ left: 6 })
  }
}

@Component
export struct D02Card {
  @State builderText: string = 'v1'; // D02

  aboutToAppear(): void {
    ProbeStore.set('D02', 'Text("' + this.builderText + '")');
  }

  @Builder
  d02Builder() {
    Text(this.builderText)
      .fontSize(11)
      .fontColor('#6B6B6B')
      .id('probe_d02')
  }

  build() {
    Column() {
      this.d02Builder()
    }
    .width('100%')
    .padding({ left: 6 })
  }
}

@Component
export struct D03Card {
  @State fontSize: number = 16; // D03

  aboutToAppear(): void {
    ProbeStore.set('D03', 'fontSize=' + this.fontSize);
  }

  build() {
    Text('@Extend fontSize=' + this.fontSize)
      .d03Size(this.fontSize)
      .fontColor('#6B6B6B')
      .id('probe_d03')
      .width('100%')
      .padding({ left: 6 })
  }
}

@Component
struct PropChild {
  @Prop propValue: string = 'a';

  aboutToAppear(): void {
    ProbeStore.set('D04', 'Prop value="' + this.propValue + '"');
  }

  build() {
    Text('@Prop 收到 value="' + this.propValue + '"')
      .fontSize(11)
      .fontColor('#6B6B6B')
      .id('probe_d04')
      .width('100%')
  }
}

@Component
export struct D04Card {
  @State propSource: string = 'a'; // D04

  build() {
    Column() {
      PropChild({ propValue: this.propSource })
    }
    .width('100%')
    .padding({ left: 6 })
  }
}

@Component
struct LinkChild {
  @Link linkValue: number;

  aboutToAppear(): void {
    ProbeStore.set('D05', 'Link 值=' + this.linkValue);
  }

  build() {
    Text('@Link 值=' + this.linkValue)
      .fontSize(11)
      .fontColor('#6B6B6B')
      .id('probe_d05')
      .width('100%')
  }
}

@Component
export struct D05Card {
  @State linkValue: number = 1; // D05

  build() {
    Column() {
      LinkChild({ linkValue: this.linkValue })
    }
    .width('100%')
    .padding({ left: 6 })
  }
}

@Component
export struct D06Card {
  @State @Watch('onWatched') watched: number = 0;

  aboutToAppear(): void {
    this.watched = 1; // D06
  }

  onWatched(propName: string): void {
    ProbeStore.set('D06', 'Watch 回调: 0→' + this.watched);
  }

  build() {
    Text('@Watch 触发后值=' + this.watched)
      .fontSize(11)
      .fontColor('#6B6B6B')
      .id('probe_d06')
      .width('100%')
      .padding({ left: 6 })
  }
}

@Component
struct ProvideChild {
  @Consume('provideKey') provided: number;

  aboutToAppear(): void {
    ProbeStore.set('D07', 'Consume 收到=' + this.provided);
  }

  build() {
    Text('@Consume 收到=' + this.provided)
      .fontSize(11)
      .fontColor('#6B6B6B')
      .id('probe_d07')
      .width('100%')
  }
}

@Component
export struct D07Card {
  @Provide('provideKey') provided: number = 0; // D07

  build() {
    Column() {
      ProvideChild()
    }
    .width('100%')
    .padding({ left: 6 })
  }
}

@Component
export struct D08Card {
  @State radius: number = 0; // D08

  aboutToAppear(): void {
    ProbeStore.set('D08', 'decoration 圆角=' + this.radius);
  }

  build() {
    Row() {
      Text('decoration 圆角=' + this.radius)
        .fontSize(11)
        .fontColor('#6B6B6B')
        .id('probe_d08')
      Row()
        .width(16)
        .height(16)
        .backgroundColor('#FF808080')
        .borderRadius(this.radius)
        .margin({ left: 6 })
    }
    .width('100%')
    .padding({ left: 6 })
  }
}

@Component
export struct D09Card {
  @State bgColor: string = '#FFFF0000'; // D09

  aboutToAppear(): void {
    ProbeStore.set('D09', this.bgColor);
  }

  build() {
    Row({ space: 6 }) {
      Text('backgroundColor=' + this.bgColor)
        .fontSize(11)
        .fontColor('#6B6B6B')
        .id('probe_d09')
      Row()
        .width(16)
        .height(16)
        .backgroundColor(this.bgColor)
    }
    .width('100%')
    .padding({ left: 6 })
  }
}

@Component
export struct D10Card {
  @State textContent: string = 'Click Me'; // D10

  aboutToAppear(): void {
    ProbeStore.set('D10', 'Text 内容 "' + this.textContent + '"');
  }

  build() {
    Text(this.textContent)
      .fontSize(11)
      .fontColor('#6B6B6B')
      .id('probe_d10')
      .width('100%')
      .padding({ left: 6 })
  }
}
