// Offline face rectangles on whole scans and overlapping tiles. No embeddings or identities.
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <Vision/Vision.h>

static NSArray *detect(CGImageRef image, size_t x, size_t y) {
    VNDetectFaceRectanglesRequest *request = [[VNDetectFaceRectanglesRequest alloc] init];
    if (![[VNDetectFaceRectanglesRequest supportedRevisions] containsIndex:3]) return nil;
    request.revision = 3;
    VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:image
                                                                         orientation:kCGImagePropertyOrientationUp
                                                                             options:@{}];
    if (![handler performRequests:@[request] error:NULL]) return nil;
    double w = CGImageGetWidth(image), h = CGImageGetHeight(image);
    NSMutableArray *boxes = [NSMutableArray array];
    for (VNFaceObservation *observation in request.results) {
        CGRect box = observation.boundingBox;
        CGFloat left = fmax(0, CGRectGetMinX(box)), right = fmin(1, CGRectGetMaxX(box));
        CGFloat top = fmax(0, 1 - CGRectGetMaxY(box)), bottom = fmin(1, 1 - CGRectGetMinY(box));
        if (left < right && top < bottom) {
            [boxes addObject:@{@"bounds": @[@(x + left * w), @(y + top * h), @(x + right * w), @(y + bottom * h)],
                               @"score": @(observation.confidence)}];
        }
    }
    return boxes;
}

static NSDictionary *process(NSURL *url) {
    CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)url, NULL);
    if (!source) return nil;
    CGImageRef image = CGImageSourceCreateImageAtIndex(source, 0, NULL);
    CFRelease(source);
    if (!image) return nil;
    size_t w = CGImageGetWidth(image), h = CGImageGetHeight(image);
    NSTimeInterval t0 = [NSProcessInfo processInfo].systemUptime;
    NSArray *whole = detect(image, 0, 0);
    NSTimeInterval t1 = [NSProcessInfo processInfo].systemUptime;
    NSMutableArray *tiles = [NSMutableArray array];
    for (size_t j = 0; whole && j < 2; j++) {
        for (size_t i = 0; whole && i < 2; i++) {
            size_t left = i ? w * 2 / 5 : 0, right = i ? w : w * 3 / 5;
            size_t top = j ? h * 2 / 5 : 0, bottom = j ? h : h * 3 / 5;
            CGImageRef tile = CGImageCreateWithImageInRect(image, CGRectMake(left, top, right - left, bottom - top));
            NSArray *boxes = tile ? detect(tile, left, top) : nil;
            if (tile) CGImageRelease(tile);
            if (boxes) [tiles addObjectsFromArray:boxes];
            else whole = nil;
        }
    }
    NSTimeInterval t2 = [NSProcessInfo processInfo].systemUptime;
    CGImageRelease(image);
    if (!whole) return nil;
    return @{@"filename": url.lastPathComponent, @"size": @[@(w), @(h)],
             @"whole": @{@"seconds": @(t1 - t0), @"boxes": whole},
             @"tiles": @{@"seconds": @(t2 - t1), @"boxes": tiles}};
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 2) return 2;
        @autoreleasepool {
            NSURL *first = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
            if (!process(first)) return 1;
        }
        NSMutableArray *scans = [NSMutableArray array];
        for (int i = 1; i < argc; i++) {
            @autoreleasepool {
                NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[i]]];
                NSDictionary *scan = process(url);
                if (!scan) return 1;
                [scans addObject:scan];
            }
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:scans options:0 error:NULL];
        if (!json) return 1;
        [[NSFileHandle fileHandleWithStandardOutput] writeData:json];
    }
    return 0;
}
