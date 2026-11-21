// The bundled fixture is a four-second, constant 24 fps, silent baseline clip.
// The server only removes the MP4 container. All pictures decode in Safari.
const frameInterval = 1000 / 24;
const expectedFrames = 96;
const canvas = document.querySelector('canvas');
const context = canvas.getContext('2d');
const state = document.querySelector('#state');

function report(event, data = {}) {
    fetch('/status?' + new URLSearchParams({event, ...data}), {cache: 'no-store'}).catch(() => {});
}

async function play() {
    const [module, bytes] = await Promise.all([
        H264bsd(),
        fetch('clip.h264').then(response => {
            if (!response.ok) throw new Error('Could not load the test clip');
            return response.arrayBuffer();
        }),
    ]);

    let loops = 0;
    const startLoop = () => {
        const decoder = new H264bsdDecoder(module);
        decoder.queueInput(bytes);
        let frame = 0;
        let image;
        let crop;
        let deadline;
        function prepareImage() {
            const width = decoder.outputPictureWidth();
            const height = decoder.outputPictureHeight();
            crop = decoder.croppingParams() ?? {width, height, left: 0, top: 0};
            if (crop.width !== 320 || crop.height !== 180) throw new Error('Unexpected clip dimensions');
            image = context.createImageData(width, height);
        }

        function drawNext(now) {
            if (deadline === undefined) deadline = now;
            if (now < deadline) {
                requestAnimationFrame(drawNext);
                return;
            }
            try {
                for (let nal = 0; nal < 16; nal++) {
                    const status = decoder.decode();
                    if (status === H264bsdDecoder.HDRS_RDY) prepareImage();
                    if (status === H264bsdDecoder.PIC_RDY) {
                        image.data.set(decoder.nextOutputPictureRGBA());
                        context.putImageData(image, -crop.left, -crop.top);
                        frame++;
                        if (frame === 1 || frame % 24 === 0) {
                            let hash = 2166136261;
                            for (let i = 0; i < image.data.length; i += 28) {
                                hash = Math.imul(hash ^ image.data[i], 16777619);
                            }
                            report('cpu-frame', {loop: loops, frame, hash: (hash >>> 0).toString(16)});
                        }
                        state.textContent = `H.264 software playback · frame ${frame} of ${expectedFrames}`;
                        deadline = Math.max(deadline + frameInterval, now);
                        requestAnimationFrame(drawNext);
                        return;
                    }
                    if (status === H264bsdDecoder.NO_INPUT) {
                        if (frame !== expectedFrames) throw new Error(`Decoded ${frame} of ${expectedFrames} frames`);
                        decoder.release();
                        loops++;
                        report('cpu-complete', {loops, frames: frame});
                        if (loops < 4) startLoop();
                        else state.textContent = 'Software playback complete';
                        return;
                    }
                    if (status !== H264bsdDecoder.RDY && status !== H264bsdDecoder.HDRS_RDY) {
                        throw new Error(`Decoder error ${status}`);
                    }
                }
                throw new Error('Decoder made no progress toward a frame');
            } catch (error) {
                decoder.release();
                fail(error);
            }
        }
        requestAnimationFrame(drawNext);
    };
    startLoop();
}

function fail(error) {
    state.textContent = error.message;
    report('cpu-error', {message: error.message});
}
play().catch(fail);
