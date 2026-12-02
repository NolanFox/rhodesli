// Offline OCR. Input is an orientation-normalized temporary image.
#import <Foundation/Foundation.h>
#import <Vision/Vision.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 3) return 2;
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        VNRecognizeTextRequest *request = [[VNRecognizeTextRequest alloc] init];
        NSString *language = [NSString stringWithUTF8String:argv[2]];
        NSUInteger revision = [VNRecognizeTextRequest supportedRevisions].lastIndex;
        NSArray *supported = [VNRecognizeTextRequest supportedRecognitionLanguagesForTextRecognitionLevel:
                              VNRequestTextRecognitionLevelAccurate revision:revision error:NULL];
        if (![supported containsObject:language]) {
            NSData *json = [NSJSONSerialization dataWithJSONObject:@{@"unsupported_language": language}
                                                           options:0 error:NULL];
            [[NSFileHandle fileHandleWithStandardOutput] writeData:json];
            return 0;
        }
        request.revision = revision;
        request.recognitionLanguages = @[language];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.usesLanguageCorrection = NO;
        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithURL:url options:@{}];
        if (![handler performRequests:@[request] error:NULL]) return 1;
        NSMutableArray *lines = [NSMutableArray array];
        for (VNRecognizedTextObservation *observation in request.results) {
            VNRecognizedText *candidate = [[observation topCandidates:1] firstObject];
            if (!candidate) continue;
            CGRect box = observation.boundingBox;
            [lines addObject:@{@"text": candidate.string, @"box": @[
                @(CGRectGetMinX(box)), @(1.0 - CGRectGetMaxY(box)),
                @(CGRectGetMaxX(box)), @(1.0 - CGRectGetMinY(box))
            ]}];
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:@{@"revision": @(request.revision), @"lines": lines}
                                                       options:0 error:NULL];
        if (!json) return 1;
        [[NSFileHandle fileHandleWithStandardOutput] writeData:json];
    }
    return 0;
}
