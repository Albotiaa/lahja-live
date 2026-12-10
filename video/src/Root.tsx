import { Composition } from "remotion";
import { Main } from "./Main";
import tl from "./timeline.json";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="LahjaLiveOpener"
    component={Main}
    durationInFrames={tl.total}
    fps={tl.fps}
    width={1920}
    height={1080}
  />
);
