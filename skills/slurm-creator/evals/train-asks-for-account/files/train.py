"""ResNet-50 on ImageNet-1k (1.28M images, read from /scratch with DALI-free torchvision loaders).
One epoch takes about 18 minutes on one A100 at batch 256; peak GPU memory about 22 GB."""
import argparse, torch, torchvision
from torch.utils.data import DataLoader
p = argparse.ArgumentParser()
p.add_argument("--data", default="/scratch/$USER/imagenet")
p.add_argument("--epochs", type=int, default=90)
p.add_argument("--batch-size", type=int, default=256)
p.add_argument("--out", default="out")
p.add_argument("--resume", default=None)
a = p.parse_args()
ds = torchvision.datasets.ImageFolder(a.data + "/train", transform=torchvision.transforms.ToTensor())
dl = DataLoader(ds, batch_size=a.batch_size, shuffle=True, num_workers=8, pin_memory=True)
model = torchvision.models.resnet50().cuda()
# ... training loop, saves a checkpoint to a.out every epoch, resumes from --resume
