#import <Foundation/Foundation.h>
#import <dispatch/dispatch.h>
int main(void) { @autoreleasepool {
 dispatch_async(dispatch_get_global_queue(QOS_CLASS_DEFAULT,0),^{
  [NSException raise:@"RiverOriginFixture" format:@"synthetic original exception reason"];
 });
 dispatch_main();
} }
