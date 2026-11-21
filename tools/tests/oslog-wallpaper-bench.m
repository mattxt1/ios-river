// Host model of delivery and filtering. Run against a private focused River log.
#import <Foundation/Foundation.h>
#include <xpc/xpc.h>

#define main oslog_main
#include "../../phone-tools/oslog.m"
#undef main

typedef enum { Broad, ProcessFilter, ProcessAndFormatFilter } BenchMode;

typedef struct {
	uint64_t delivered, formatted, retained, fingerprint;
} BenchCounts;

static void receive(xpc_object_t raw, BenchMode mode, BenchCounts *counts)
{
	counts->delivered++;
	NSString *process = [@(xpc_dictionary_get_string(raw, "process_path")) lastPathComponent];
	if (!wallpaper_process(process))
		return;
	NSString *sender = [@(xpc_dictionary_get_string(raw, "sender_path")) lastPathComponent];
	BOOL springboard = [process isEqualToString:@"SpringBoard"] && [sender isEqualToString:@"SpringBoard"];
	if (!(wallpaper_sender(process, sender) || springboard))
		return;
	const char *known_format = xpc_dictionary_get_string(raw, "format");
	if (mode == ProcessAndFormatFilter && known_format &&
	    [process isEqualToString:@"PosterBoard"] && [sender isEqualToString:@"PosterBoard"] &&
	    wallpaper_boot_noise(@(known_format)))
		return;
	counts->formatted++;
	NSString *message = @(xpc_dictionary_get_string(raw, "message"));
	const char *stage = wallpaper_stage(process, sender, message);
	if (!stage || [message hasPrefix:@"Operations active "] ||
	    [message hasPrefix:@"Prewarm Assertion was not acquired;"])
		return;
	counts->retained++;
	counts->fingerprint = counts->fingerprint * 16777619u ^ (uint64_t)message.hash;
}

static xpc_object_t fixture(NSString *process, NSString *sender, NSString *message)
{
	xpc_object_t raw = xpc_dictionary_create(NULL, NULL, 0);
	xpc_dictionary_set_string(raw, "process_path", [@"/System/Library/" stringByAppendingString:process].UTF8String);
	xpc_dictionary_set_string(raw, "sender_path", [@"/System/Library/" stringByAppendingString:sender].UTF8String);
	xpc_dictionary_set_string(raw, "message", message.UTF8String);
	// The saved text has no format field. Model the four exact compiled
	// format prefixes only when their expanded message has that prefix.
	if ([process isEqualToString:@"PosterBoard"] && [sender isEqualToString:@"PosterBoard"] &&
	    wallpaper_boot_noise(message))
		xpc_dictionary_set_string(raw, "format", message.UTF8String);
	return raw;
}

int main(int argc, const char **argv)
{
	@autoreleasepool {
		if (argc != 4) {
			fprintf(stderr, "usage: wallpaper-bench TRACE REPETITIONS EXTRA_UNRELATED_PER_ROW\n");
			return 2;
		}
		int repeats = atoi(argv[2]), unrelated = atoi(argv[3]);
		if (repeats < 1 || unrelated < 0)
			return 2;
		NSString *log = [NSString stringWithContentsOfFile:@(argv[1]) encoding:NSUTF8StringEncoding error:NULL];
		NSRegularExpression *pattern = [NSRegularExpression regularExpressionWithPattern:
		    @"^CT=\\d+ \\S+ .. (SpringBoard|PosterBoard)\\[\\d+\\] \\(([^)]*)\\) (.*)$"
		    options:NSRegularExpressionAnchorsMatchLines error:NULL];
		NSMutableArray *corpus = [NSMutableArray array];
		for (NSTextCheckingResult *match in [pattern matchesInString:log ?: @"" options:0
		                                     range:NSMakeRange(0, log.length)])
			[corpus addObject:fixture([log substringWithRange:[match rangeAtIndex:1]],
			                          [log substringWithRange:[match rangeAtIndex:2]],
			                          [log substringWithRange:[match rangeAtIndex:3]])];
		if (corpus.count == 0)
			return 2;
		xpc_object_t noise = fixture(@"OtherProcess", @"CoreFoundation", @"unrelated notification");
		const char *labels[] = {"broad", "process-only", "process-and-format"};
		uint64_t baseline_count = 0, baseline_fingerprint = 0;
		for (BenchMode mode = Broad; mode <= ProcessAndFormatFilter; mode++) {
			BenchCounts counts = {0};
			int64_t start = capture_cpu_us();
			for (int pass = 0; pass < repeats; pass++)
				@autoreleasepool {
					for (xpc_object_t event in corpus) {
						if (mode == Broad)
							for (int i = 0; i < unrelated; i++)
								receive(noise, mode, &counts);
						receive(event, mode, &counts);
					}
				}
			int64_t cpu = capture_cpu_us() - start;
			if (mode == Broad) {
				baseline_count = counts.retained;
				baseline_fingerprint = counts.fingerprint;
			} else if (counts.retained != baseline_count || counts.fingerprint != baseline_fingerprint) {
				fprintf(stderr, "retained records changed\n");
				return 1;
			}
			printf("%s rows=%lu repeats=%d unrelated_per_row=%d delivered=%" PRIu64
			       " formatted=%" PRIu64 " retained=%" PRIu64 " cpu_us=%" PRId64 "\n",
			       labels[mode], (unsigned long)corpus.count, repeats, unrelated, counts.delivered,
			       counts.formatted, counts.retained, cpu);
		}
	}
	return 0;
}
