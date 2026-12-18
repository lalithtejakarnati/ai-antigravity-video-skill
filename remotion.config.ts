import { Config } from '@remotion/cli/config';

Config.setEntryPoint('remotion/index.ts');
Config.setVideoImageFormat('jpeg');
Config.setOverwriteOutput(true);
Config.setDelayRenderTimeoutInMilliseconds(60000);
Config.setChromiumOpenGlRenderer(
  process.env.SOFTWARE_GL === '1' || process.env.CI === 'true' ? 'swangle' : 'angle'
);
