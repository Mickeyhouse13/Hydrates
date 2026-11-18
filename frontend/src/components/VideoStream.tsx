/** MJPEG video stream with mode/kind overlay. */
import { useState } from 'react';
import { Box, Badge, Group, ActionIcon, Image } from '@mantine/core';
import { IconPlayerPause, IconPlayerPlay } from '@tabler/icons-react';
import { videoStreamUrl, videoFrameUrl } from '../utils/api';

interface Props {
  /** Current operating mode */
  mode: string;
  width?: number;
  height?: number;
}

export function VideoStream({ mode, width = 640, height = 480 }: Props) {
  const [paused, setPaused] = useState(false);

  return (
    <Box pos="relative" style={{ maxWidth: width }}>
      {paused ? (
        <Image
          src={videoFrameUrl()}
          alt="Last captured frame"
          w={width}
          h={height}
          fit="contain"
          bg="dark.9"
        />
      ) : (
        <img
          src={videoStreamUrl()}
          alt="Live MJPEG stream"
          style={{ width: '100%', maxWidth: width, height: 'auto', background: '#111' }}
        />
      )}

      {/* Overlay badges */}
      <Group pos="absolute" top={8} left={8} gap={4}>
        <Badge size="xs" color={mode === 'SIMULATION' ? 'yellow' : mode === 'REPLAY' ? 'blue' : 'green'}>
          {mode}
        </Badge>
      </Group>

      <Group pos="absolute" bottom={8} right={8}>
        <ActionIcon
          variant="filled"
          color="dark"
          onClick={() => setPaused(!paused)}
          title={paused ? 'Resume stream' : 'Pause stream'}
        >
          {paused ? <IconPlayerPlay size={16} /> : <IconPlayerPause size={16} />}
        </ActionIcon>
      </Group>
    </Box>
  );
}
