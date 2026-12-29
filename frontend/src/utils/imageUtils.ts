/**
 * Utility functions for image processing
 */

export const compressImage = async (file: File, maxWidth = 800, quality = 0.7): Promise<File> => {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.readAsDataURL(file);
        reader.onload = (event) => {
            const img = new Image();
            img.src = event.target?.result as string;
            img.onload = () => {
                const canvas = document.createElement('canvas');
                let width = img.width;
                let height = img.height;

                if (width > maxWidth) {
                    height = Math.round((height * maxWidth) / width);
                    width = maxWidth;
                }

                canvas.width = width;
                canvas.height = height;
                const ctx = canvas.getContext('2d');
                if (!ctx) {
                    reject(new Error('Failed to get canvas context'));
                    return;
                }

                ctx.drawImage(img, 0, 0, width, height);
                canvas.toBlob((blob) => {
                    if (!blob) {
                        reject(new Error('Failed to convert canvas to blob'));
                        return;
                    }
                    const compressedFile = new File([blob], file.name.replace(/\.[^/.]+$/, "") + ".webp", {
                        type: 'image/webp',
                        lastModified: Date.now()
                    });
                    resolve(compressedFile);
                }, 'image/webp', quality);
            };
            img.onerror = (err) => reject(err);
        };
        reader.onerror = (err) => reject(err);
    });
};

interface Cut { left: number; top: number; width: number; height: number; scale: number }

/** Part of a picture, drawn again as a JPEG. That leaves out what a phone hides in a photo, such as where it was taken.
 * It fails when the file is not a picture this browser can read. */
async function redraw(file: File, cut: (width: number, height: number) => Cut): Promise<File> {
    const url = URL.createObjectURL(file);
    try {
        const picture = new Image();
        picture.src = url;
        await picture.decode().catch(() => { throw new Error('This picture could not be read. Try another one.'); });
        const { left, top, width, height, scale } = cut(picture.naturalWidth, picture.naturalHeight);
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(width * scale));
        canvas.height = Math.max(1, Math.round(height * scale));
        const context = canvas.getContext('2d');
        if (!context) throw new Error('This browser cannot draw pictures');
        context.fillStyle = '#fff'; // a JPEG has no transparent parts
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(picture, left, top, width, height, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.85));
        if (!blob) throw new Error('The picture could not be saved');
        return new File([blob], `${file.name.replace(/\.[^.]*$/, '')}.jpg`, { type: 'image/jpeg' });
    } finally {
        URL.revokeObjectURL(url);
    }
}

/** The whole picture, at most this many pixels on its longest side. */
export const shrinkPicture = (file: File, longest = 2000) =>
    redraw(file, (width, height) => ({ left: 0, top: 0, width, height, scale: Math.min(1, longest / Math.max(width, height)) }));

/** The middle of a picture as a strip, four times as wide as it is high. */
export const cutToStrip = (file: File, widest = 1280) => redraw(file, (width, height) => {
    const strip = Math.min(width, height * 4);
    return { left: (width - strip) / 2, top: (height - strip / 4) / 2, width: strip, height: strip / 4, scale: Math.min(1, widest / strip) };
});
